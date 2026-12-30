"""Trial harness controls. No terms from the evaluation labels."""
from io import BytesIO

import pytest
from reportlab.pdfgen.canvas import Canvas

from benchmark.phase25e.audit import check_entry
from benchmark.phase25e.score import location, pair_probe, score, text_probe
from services.citations import Verifier
from services.extraction import extract_pdf
from services.structure import reconstruct


@pytest.mark.parametrize("body,expected", [
    ("qXaX", "absent"), ("q X a X", "absent"), ("xxx", "multiple"),
    ("abx x", "spacing"), ("abxx", "unique")])
def test_occurrences(body, expected):
    assert location(body, "xx") == expected


def test_no_other_reader_can_replace_native_quote():
    probe = [1, "unit", "one two"]
    outputs = {"pypdf": {"status": "ok", "text": "one\ntwo"},
               "docling": {"status": "ok", "text": "one two"},
               "pymupdf": {"status": "blank", "text": ""}}
    result = text_probe(probe, outputs, None, None, None)
    assert result["stage"] == "canonical_spacing"
    assert result["readers"] == dict(pypdf="spacing", docling="unique", pymupdf="blank")


def test_unavailable_pages_remain_in_denominator():
    labels = {"probes": [[n, "check", "X"] for n in range(1, 4)]}
    row = score(labels, {}, None, None, None)
    check_entry(row, labels)
    assert [p["stage"] for p in row["probes"]] == ["missing_page"] * 3
    row["probes"].pop()
    with pytest.raises(AssertionError):
        check_entry(row, labels)


def test_missing_and_repeated_cells_are_not_repaired():
    pair = [1, "evidence", "turn", "west"]
    graph = {"fragments": {str(i): dict(page=1, reader="docling", span={"kind": "cell"}, text=text)
                           for i, text in enumerate(("turn", "turn", "south"))}}
    result = pair_probe(pair, graph, None)
    assert result["stage"] == "cell_identity" and result["counts"] == [2, 0]


def test_replay_and_hold_are_distinct():
    buffer = BytesIO()
    pdf = Canvas(buffer, invariant=True)
    pdf.drawString(40, 100, "gold violet")
    pdf.showPage()
    pdf.save()
    data = buffer.getvalue()
    report = extract_pdf(data)
    graph = reconstruct(report)
    outputs = report["pages"][0]["outputs"]
    probe = [1, "color", "gold"]
    verifier = Verifier(data, graph)
    result = text_probe(probe, outputs, graph, verifier, None)
    assert result["stage"] == "hold" and result["mutation_rejected"]
    assert text_probe(probe, outputs, graph, None, None)["stage"] == "replay"
    assert text_probe(probe, outputs, None, None, None)["stage"] == "structure"


@pytest.mark.parametrize("resume", [False, True])
def test_inspection_through_handoff_and_raw_audit(tmp_path, monkeypatch, resume):
    from hashlib import sha256
    from benchmark.phase25e import run
    from benchmark.phase25e.audit import raw_check
    from services.extraction import assemble, models
    from services.inspection import capture_source

    # A controlled layout label keeps this test independent of local model availability.
    text = "The yellow parcel arrives tomorrow."
    buffer = BytesIO()
    doc = Canvas(buffer, invariant=True)
    doc.drawString(40, 700, text)
    doc.showPage()
    doc.save()
    raw = buffer.getvalue()
    source = dict(id="unit", pages=1, size=len(raw), sha256=sha256(raw).hexdigest())
    labels = dict(probes=[[1, "a", "yellow"], [1, "b", "parcel"], [1, "c", "tomorrow."]])
    (tmp_path / "unit.pdf").write_bytes(raw)
    run.write(tmp_path / "labels.json", {"unit": labels})
    monkeypatch.setattr(run, "HERE", tmp_path)

    def adapter(data, n, **kwargs):
        assert data == raw and n == 1
        return assemble([(text, dict(kind="text", box=[40, 120, 370, 145]))],
                        dict(units="docling_page_points", width=600, height=800, origin="top_left"))

    monkeypatch.setattr(models, "build", lambda _: (adapter, dict(test=True)))
    output = tmp_path / "unit"
    if resume:
        output.mkdir()
        run.write(output / "inventory.json", capture_source(raw))
        run.write(output / "readers.json", extract_pdf(raw, readers=run.READERS, layout_roles=True))
    run.process(tmp_path, output, source, resume=resume)
    row = run.read(output / "outcome.json")
    assert not row["errors"] and row["inventory_disagreements"] == 0
    assert all(t["stage"] == "delivered" and t["mutation_rejected"] for t in row["probes"])
    check_entry(row, labels)
    raw_check(tmp_path, source, labels, row)
    row["probes"][1]["readers"]["docling"] = "absent"
    with pytest.raises(AssertionError):
        raw_check(tmp_path, source, labels, row)
