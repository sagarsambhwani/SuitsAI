"""Real PDF controls, with explicit synthetic layout labels where needed."""
from copy import deepcopy
from io import BytesIO
import json
import sys

import pytest
from reportlab.pdfgen.canvas import Canvas

from services.citations import Verifier, propose, verify_pair
from services.citations.__main__ import main
from services.extraction import assemble, extract_pdf, models
from services.review.documents import ingest
from services.review.workflow import Citation
from services.structure import reconstruct


def pdf(*pages):
    stream = BytesIO()
    doc = Canvas(stream, invariant=True)
    for text in pages:
        for i, line in enumerate(text.splitlines()):
            doc.drawString(40, 780 - 15 * i, line)
        doc.showPage()
    doc.save()
    return stream.getvalue()


def native(*texts, pages=None):
    raw = pdf(*texts)
    index = reconstruct(extract_pdf(raw, pages=pages))
    return raw, index, Verifier(raw, index)


def tagged(monkeypatch, parts, text=None):
    raw = pdf(text or "\n".join(t for t, _ in parts))

    def adapter(data, page, **kwargs):
        assert data == raw and page == 1
        frame = dict(units="docling_page_points", origin="top_left", width=600, height=800)
        return assemble([(v, dict(box=[40, 10+i*15, 400, 22+i*15], **info))
                         for i, (v, info) in enumerate(parts)], frame)

    monkeypatch.setattr(models, "build", lambda name: (adapter, {"test": True}))
    report = extract_pdf(raw, readers=["pypdf", "pymupdf", "docling"])
    index = reconstruct(report)
    return raw, index, Verifier(raw, index, replay_models=True)


def test_native_offsets_preserve_whitespace_and_hold_incomplete_layout():
    raw, index, verifier = native("Line  one\nLine two")
    payload = propose(index, [("1:pypdf:0", 4, 14)])
    result = verifier.verify_bundle(payload)
    assert result["evidence"]["parts"][0]["text"] == "  one\nLine"
    assert "layout_unavailable" in result["blockers"]
    with pytest.raises(ValueError, match="Review required"):
        verifier.as_citation(payload, ingest("sample.pdf", raw))


@pytest.mark.parametrize("field,change", [
    ("reader", "pymupdf"), ("fragment", "1:pypdf:1"), ("start", True), ("end", 999),
    ("page", 2), ("page", True), ("start", -1), ("start", 2), ("end", 4),
    ("text", "Seven"), ("text", "seven "), ("text", "se ven"), ("extra", "new")])
def test_quote_edits_are_not_repaired(field, change):
    _, index, verifier = native("seven seven", "seven")
    payload = propose(index, [("1:pypdf:0", 0, 5)])
    payload["parts"][0][field] = change
    with pytest.raises(ValueError):
        verifier.verify_bundle(payload)


@pytest.mark.parametrize("field", ["schema", "source", "index", "relation", "parts"])
def test_invalid_envelope(field):
    _, index, verifier = native("Any content")
    payload = propose(index, ["1:pypdf:0"])
    payload[field] = None
    with pytest.raises(ValueError):
        verifier.verify_bundle(payload)


@pytest.mark.parametrize("field", ["review", "geometry", "versions", "snapshot"])
def test_modified_graph_and_same_text_different_pdf(field):
    raw, index, _ = native("All facts")
    if field == "geometry":
        index["fragments"]["1:pymupdf:0"]["span"]["box"][0] += 1
    elif field == "versions":
        index["versions"]["pypdf"] = "different"
    elif field == "review":
        index["review"] = []
    else:
        index["fragments"]["1:pypdf:0"]["text"] = "invented"
    with pytest.raises(ValueError, match="Index differs"):
        Verifier(raw, index)
    with pytest.raises(ValueError, match="Source identity"):
        Verifier(raw + b"\n", index)


def test_target_bridge_reverifies_actual_document(monkeypatch):
    raw, index, verifier = tagged(monkeypatch, [("A blue ticket", dict(kind="text"))])
    data = propose(index, [("1:pypdf:0", 2, 6)])
    doc = ingest("example.pdf", raw)
    assert verifier.as_citation(data, doc) == Citation(doc.id, doc.digest, 1, 2, "blue")
    with pytest.raises(ValueError, match="Wrong target"):
        verifier.as_citation(data, ingest("other.pdf", pdf("A red ticket")))
    doc.raw += b"\n"
    with pytest.raises(ValueError, match="Source identity"):
        verifier.as_citation(data, doc)
    with pytest.raises(ValueError, match="opt-in"):
        Verifier(raw, index)


def test_long_quote_not_truncated(monkeypatch):
    raw, index, verifier = tagged(monkeypatch, [("q"*1401, dict(kind="text"))])
    data = propose(index, [("1:pypdf:0", 0, 1401)])
    assert "overlength" in verifier.verify_bundle(data)["blockers"]
    with pytest.raises(ValueError, match="overlength"):
        verifier.as_citation(data, ingest("long.pdf", raw))
    assert "overlength" not in verifier.verify_bundle(
        propose(index, [("1:pypdf:0", 0, 1400)]))["blockers"]


def test_section_and_note_direction_and_no_clipping(monkeypatch):
    _, index, verifier = tagged(monkeypatch, [("Title", dict(kind="section_header")),
                                              ("Text[2]", dict(kind="text")),
                                              ("[2] Note", dict(kind="footnote"))])
    a, b, c = [f"1:docling:{i}" for i in range(3)]
    for kind, ids in (("section", [a, b]), ("note", [b, c])):
        result = verifier.verify_bundle(propose(index, ids, kind))
        assert {"note_context", "multiple_spans"} <= set(result["blockers"])
        with pytest.raises(ValueError, match="relationship"):
            verifier.verify_bundle(propose(index, ids[::-1], kind))
    with pytest.raises(ValueError, match="complete fragments"):
        verifier.verify_bundle(propose(index, [(b, 6, 9), c], "note"))


def test_table_neighbor_and_header_must_belong_together(monkeypatch):
    parts = [(value, dict(kind="cell", table="local", rows=[i//2, i//2+1],
                          columns=[i%2, i%2+1], column_header=i < 2))
             for i, value in enumerate(["A", "B", "one", "two"])]
    _, index, verifier = tagged(monkeypatch, parts)
    a, b, c, d = [f"1:docling:{i}" for i in range(4)]
    for kind, valid, invalid in (("neighbors", [c, d], [b, c]), ("header", [a, c], [a, d])):
        result = verifier.verify_bundle(propose(index, valid, kind))
        assert "table_context" in result["blockers"]
        with pytest.raises(ValueError, match="relationship"):
            verifier.verify_bundle(propose(index, invalid, kind))


def test_multi_page_separate_only_and_source_roles():
    raw, index, verifier = native("A", "B")
    _, policy, other = native("C")
    data = propose(index, ["1:pypdf:0", "2:pypdf:0"], "context")
    own = propose(policy, ["1:pypdf:0"])
    pair = verify_pair(verifier, data, other, own)
    assert [p["text"] for p in pair["rule"]["evidence"]["parts"]] == ["A\n", "B\n"]
    with pytest.raises(ValueError, match="distinct"):
        verify_pair(verifier, data, verifier, data)
    with pytest.raises(ValueError, match="identity"):
        verify_pair(other, data, verifier, own)
    with pytest.raises(ValueError, match="multiple_spans"):
        verifier.as_citation(data, ingest("multi.pdf", raw))
    for mode in ("reverse", "collapse", "duplicate"):
        edited = deepcopy(data)
        if mode == "reverse":
            edited["parts"].reverse()
        elif mode == "collapse":
            edited["relation"] = "single"
        else:
            edited["parts"][1] = edited["parts"][0]
        with pytest.raises(ValueError):
            verifier.verify_bundle(edited)


def test_skipped_pages_and_same_page_context():
    _, index, verifier = native("First", "Second", pages=[2])
    assert "pages_not_supplied" in verifier.verify_bundle(propose(index, ["2:pypdf:0"]))["blockers"]
    with pytest.raises(ValueError, match="Unordered"):
        verifier.verify_bundle(propose(index, ["2:pypdf:0", "2:pymupdf:0"], "context"))


def test_blank_text_or_empty_selection_rejected():
    _, index, _ = native("Hello   World")
    for selections in ([], [("1:pypdf:0", 5, 7)], [("1:pypdf:0", 4, 4)]):
        with pytest.raises(ValueError):
            propose(index, selections)


def test_cli_roundtrip_does_not_overwrite(tmp_path, monkeypatch):
    raw, index, _ = native("Hello")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.pdf").write_bytes(raw)
    (tmp_path / "idx.json").write_text(json.dumps(index))
    monkeypatch.setattr(sys, "argv", ["cite", "make", "idx.json", "request.json", "1:pypdf:0"])
    main()
    monkeypatch.setattr(sys, "argv", ["cite", "verify", "source.pdf", "idx.json", "request.json", "out.json"])
    for code in (1, 2):
        with pytest.raises(SystemExit) as event:
            main()
        assert event.value.code == code
    assert json.loads((tmp_path / "out.json").read_bytes())["status"] == "reproduced"
