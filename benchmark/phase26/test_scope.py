"""Independent document controls. No evaluation labels or issuer-specific patterns."""
from copy import deepcopy
from io import BytesIO

import pytest
from reportlab.pdfgen.canvas import Canvas

from services.citations import Verifier, propose, verify_pair
from services.citations.scope import EvidenceVerifier
from services.extraction import assemble, extract_pdf, models
from services.review.documents import ingest
from services.structure import reconstruct


def build(monkeypatch, lines, layout=None, second=None, pages=None):
    stream = BytesIO()
    c = Canvas(stream, invariant=True)
    for text in [lines] + ([[second]] if second else []):
        for i, value in enumerate(text):
            c.drawString(40, 750 - i * 60, value)
        c.showPage()
    c.save()
    raw = stream.getvalue()

    def adapter(data, n, **kwargs):
        assert data == raw
        if layout == "failure":
            raise ValueError("unavailable")
        parts = (layout if n == 1 and layout is not None
                 else [(v, {}) for v in (lines if n == 1 else [second])])
        return assemble([(v, dict({"kind": "text", "box": [40, i*60, 540, i*60+18]}, **meta))
                         for i, (v, meta) in enumerate(parts)],
                        dict(units="docling_page_points", origin="top_left", width=600, height=800))

    monkeypatch.setattr(models, "build", lambda name: (adapter, {"fixture": True}))
    report = extract_pdf(raw, pages=pages, readers=["pypdf", "pymupdf", "docling"])
    index = reconstruct(report)
    verifier = EvidenceVerifier(raw, index, replay_models=True)
    return raw, index, verifier


def select(index, text):
    fragment = "1:pypdf:0"
    start = index["fragments"][fragment]["text"].index(text)
    return propose(index, [(fragment, start, start+len(text))])


@pytest.mark.parametrize("sentence", ["The tray weighs 72 kg.", "Amber items travel east."])
def test_unrelated_warning_preserved(monkeypatch, sentence):
    raw, index, verifier = build(monkeypatch, [sentence, "Footer label"],
                                 [(sentence, {}), ("Misread label", {"kind": "page_footer"})])
    request = select(index, sentence)
    result = verifier.verify_bundle(request)
    assert not result["blockers"]
    assert result["scope"]["page_blockers"] == Verifier.verify_bundle(verifier, request)["blockers"]
    assert {w["reason"] for w in result["scope"]["advisory"]} == {
        "incomplete_native_coverage", "alignment_unmatched"}
    assert set(result["scope"]["support"]) == {"pymupdf", "docling"}
    assert verifier.as_citation(request, ingest("sample.pdf", raw)).text == sentence


def test_clean_heading_is_traced(monkeypatch):
    raw, index, verifier = build(monkeypatch, ["Routing", "Take the east path."],
                                  [("Routing", {"kind":"section_header"}), ("Take the east path.", {})])
    request = select(index, "Take the east path.")
    result = verifier.verify_bundle(request)
    assert not result["blockers"] and result["scope"]["dependencies"] == ["1:docling:0"]
    assert verifier.as_citation(request, ingest("sample.pdf", raw)).start > 0


def test_ambiguous_heading_and_conflicting_region(monkeypatch):
    sentence = "Take the east path."
    for layout, expected in [
        ([("Route XX", {"kind": "section_header"}), (sentence, {})], "unverified_heading"),
        ([(sentence, {}), ("Take the west path.", {"box":[40, 6, 540, 17]})], "alignment_unmatched"),
        ([(sentence, {}), ("Other", {"box":[0,0,0,0]})], "alignment_unmatched"),
        ([(sentence, {}), (sentence, {})], "missing_or_repeated_support")]:
        _, index, verifier = build(monkeypatch, ["Route", sentence], layout)
        assert expected in verifier.verify_bundle(select(index, sentence))["blockers"]


@pytest.mark.parametrize("line,quote,reason", [
    ("Dispatch within 10 days unless recalled.", "Dispatch within 10 days", "scope_requires_review"),
    ("Do not release the parcel.", "release the parcel", "scope_requires_review"),
    ("Lift 1200 kg.", "200 kg", "clipped_token"),
    ("Carry 2,300 boxes.", "300 boxes", "clipped_token"),
    ("Charge 8.75% today.", "8.75", "clipped_token"),
    ("Carry 16.55 kg.", "16", "clipped_token"),
    ("Repeat blue blue.", "blue", "repeated_native_text"),
    ("Update now[2].", "Update now", "unresolved_note"),
])
def test_incomplete_context(monkeypatch, line, quote, reason):
    raw, index, verifier = build(monkeypatch, [line])
    request = select(index, quote)
    assert reason in verifier.verify_bundle(request)["blockers"]
    with pytest.raises(ValueError, match="Review required"):
        verifier.as_citation(request, ingest("input.pdf", raw))


def test_conditions_outside_selection(monkeypatch):
    for lines, second in [(["Send a copy.", "Except for parcels."], None),
                          (["Send a copy."], "Except for parcels.")]:
        _, index, verifier = build(monkeypatch, lines, second=second)
        assert "scope_requires_review" in verifier.verify_bundle(select(index, lines[0]))["blockers"]


def test_disagreed_value_held_even_with_correct_substring(monkeypatch):
    _, index, verifier = build(monkeypatch, ["Send 620 units."], [("Send 62 units.", {})])
    for quote in ("620", "Send"):
        assert verifier.verify_bundle(select(index, quote))["blockers"]


def test_linked_note_and_missing_header(monkeypatch):
    line = "Place items here*"
    _, index, verifier = build(monkeypatch, [line, "* Later"],
                               [(line, {}), ("* Later", {"kind":"footnote"})])
    result = verifier.verify_bundle(select(index, "Place items here"))
    assert "note_context" in result["blockers"] and "1:docling:1" in result["scope"]["dependencies"]
    cell = dict(kind="cell", rows=[0,1], columns=[0,1], table="local")
    _, index, verifier = build(monkeypatch, ["Item"], [("Item", cell)])
    assert {"no_column_header", "table_context"} <= set(
        verifier.verify_bundle(select(index, "Item"))["blockers"])


def test_incomplete_and_failed_pages(monkeypatch):
    for args, reason in [(dict(layout="failure"), "reader_failed"),
                         (dict(second="more", pages=[1]), "pages_not_supplied")]:
        _, index, verifier = build(monkeypatch, ["Data"], **args)
        assert reason in verifier.verify_bundle(select(index, "Data"))["blockers"]


def test_bundle_order_and_identity_checks_remain(monkeypatch):
    raw, index, verifier = build(monkeypatch, ["Order 76"], second="Another page")
    request = propose(index, ["1:pypdf:0", "2:pypdf:0"], "context")
    assert "multiple_spans" in verifier.verify_bundle(request)["blockers"]
    request["parts"].reverse()
    with pytest.raises(ValueError):
        verifier.verify_bundle(request)
    request = select(index, "Order 76")
    with pytest.raises(ValueError):
        verify_pair(verifier, request, verifier, request)
    with pytest.raises(ValueError):
        EvidenceVerifier(raw + b"\n", index, replay_models=True)
    altered = deepcopy(index)
    altered["versions"]["docling"] = "different"
    with pytest.raises(ValueError):
        EvidenceVerifier(raw, altered, replay_models=True)
    request["parts"][0]["text"] = "Order 77"
    with pytest.raises(ValueError):
        verifier.verify_bundle(request)


def test_missing_row_continuation_stays_on_hold(monkeypatch):
    first = "Morning"
    second = "Transit"
    raw, _, _ = build(monkeypatch, [first], second=second)

    def split(data, page, **kwargs):
        meta = dict(kind="cell", box=[10, 10, 180, 40], table="split", rows=[0,1], columns=[0,1])
        return assemble([((first if page == 1 else second), meta)],
                        dict(units="docling_page_points", origin="top_left", width=600, height=800))

    monkeypatch.setattr(models, "build", lambda _: (split, {"fixture": True}))
    index = reconstruct(extract_pdf(raw, readers=["pypdf", "pymupdf", "docling"]))
    verifier = EvidenceVerifier(raw, index, replay_models=True)
    result = verifier.verify_bundle(select(index, first))
    assert {"table_context", "possible_table_continuation"} <= set(result["blockers"])


def test_non_native_proposal_cannot_inherit_local_clearance(monkeypatch):
    _, index, verifier = build(monkeypatch, ["Continue"])
    result = verifier.verify_bundle(propose(index, ["1:docling:0"]))
    assert "noncanonical_reader" in result["blockers"] and not result["scope"]["support"]
