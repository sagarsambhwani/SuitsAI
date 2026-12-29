"""Constructed controls, independent of evaluation PDFs and domain language."""
import json
import sys
from io import BytesIO
from types import SimpleNamespace

import pymupdf
import pypdf
import pytest

from services import extraction as x
from services.extraction import models
from services.extraction.__main__ import main


def fixture(*texts, rotation=0):
    with pymupdf.open() as doc:
        for value in texts:
            p = doc.new_page(width=400, height=500)
            if value is not None:
                p.insert_text((20, 40), value)
                p.insert_text((20, 100), value)
            p.set_rotation(rotation)
        return doc.tobytes()


@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
@pytest.mark.parametrize("value", ("Cedar 3.05", "Quartz 0.20"))
def test_repeat_fragments_and_reader_order(rotation, value):
    raw = fixture(None, value, rotation=rotation)
    a = x.extract_pdf(raw)
    b = x.extract_pdf(raw, readers=x.NATIVE[::-1], pages=[2])
    assert not a["partial"] and a["pages"][1] == b["pages"][0]
    assert all(r["status"] == "blank" for r in a["pages"][0]["outputs"].values())
    assert a["pages"][0]["comparisons"][0]["exact"] is None
    out = a["pages"][1]["outputs"]
    assert out["pymupdf"]["frame"]["rotation"] == rotation
    assert out["pymupdf"]["frame"]["bounds"] == [0, 0, 400, 500]
    for row in out.values():
        assert row["text"].count(value) == 2
        for s in row["spans"]:
            assert x.digest(row["text"][s["start"]:s["end"]]) == s["sha256"]
    assert len(out["pymupdf"]["spans"]) == 2


def test_blanks_and_failures_never_form_consensus(monkeypatch):
    def fail(*args):
        raise RuntimeError("source text")
    monkeypatch.setattr(x, "native_blocks", fail)
    result = x.extract_pdf(fixture("Hello"))
    page = result["pages"][0]
    assert result["partial"] and "source text" not in json.dumps(result)
    assert page["outputs"]["pymupdf"] == dict(status="failed", error="RuntimeError")
    assert page["outputs"]["pypdf"]["status"] == "ok"
    assert page["comparisons"][0]["same_nonspace"] is None


def test_missing_model_is_explicit(monkeypatch):
    def fail(name):
        raise ImportError
    monkeypatch.setattr(models, "build", fail)
    report = x.extract_pdf(fixture("Hello"), readers=x.READERS)
    assert report["partial"] and report["errors"] == {"docling": "ImportError", "rapidocr": "ImportError"}
    page = report["pages"][0]
    assert len(page["comparisons"]) == 6
    assert sum(p["exact"] is not None for p in page["comparisons"]) == 1


def test_compared_as_written_without_normalizing_numbers():
    def observed(xstr):
        return x.assemble([(xstr, {})], None)
    a, b, c = observed("1.0"), observed("1. 0"), observed("10")
    r = x.compare_outputs(dict(a=a, b=b, c=c), True)
    assert [p["same_nonspace"] for p in r] == [True, False, False]
    assert not any(p["exact"] for p in r)
    assert x.compare_outputs(dict(a=a, b=a), False)[0]["exact"] is None


def test_reader_page_count_mismatch(monkeypatch):
    shorter = pypdf.PdfReader(BytesIO(fixture("short")))
    monkeypatch.setattr(x.pypdf, "PdfReader", lambda f: shorter)
    result = x.extract_pdf(fixture("first", "last"))
    assert result["partial"] and not result["aligned"]
    assert len(result["pages"]) == 2
    assert result["pages"][1]["outputs"]["pypdf"]["status"] == "failed"
    assert all(p["comparisons"][0]["exact"] is None for p in result["pages"])


def test_ocr_confidence_geometry_and_size_guard(monkeypatch):
    polygon = [[1, 3], [100, 3], [100, 20], [1, 20]]
    response = SimpleNamespace(txts=["example"], boxes=[polygon], scores=[0.8])
    with pymupdf.open(stream=fixture("rotated", rotation=90), filetype="pdf") as pdf:
        record = models._ocr(lambda _: response, pdf, 1)
        assert record["frame"]["width"] > record["frame"]["height"]
        assert record["spans"][0]["polygon"] == polygon
        assert record["spans"][0]["confidence"] == 0.8
        response.scores = []
        with pytest.raises(ValueError):
            models._ocr(lambda _: response, pdf, 1)
        monkeypatch.setattr(models, "MAX_PIXELS", 5)
        with pytest.raises(ValueError, match="Raster"):
            models._ocr(lambda _: response, pdf, 1)


def test_limits_and_invalid_choices():
    w = pypdf.PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.encrypt("demo")
    encrypted = BytesIO()
    w.write(encrypted)
    for raw in (encrypted.getvalue(), b"bad", b"%PDF-" + bytes(x.MAX_BYTES), fixture(*([None] * 201))):
        with pytest.raises(ValueError):
            x.extract_pdf(raw)
    for opts in (dict(pages=[]), dict(pages=[0]), dict(pages=[2]), dict(pages=[1, 1]),
                 dict(readers=[]), dict(readers=["missing"]), dict(readers=["pypdf"] * 2)):
        with pytest.raises(ValueError):
            x.extract_pdf(fixture("test"), **opts)


def test_local_only_no_overwrite(tmp_path, monkeypatch):
    src, out = tmp_path / "unrelated.bin", tmp_path / "raw.json"
    src.write_bytes(fixture("abc"))
    monkeypatch.setattr(sys, "argv", ["extraction", str(src), str(out)])
    main()
    assert not json.loads(out.read_bytes())["partial"]
    saved = out.read_bytes()
    with pytest.raises(SystemExit):
        main()
    assert out.read_bytes() == saved

def test_limit_applies_to_each_reader_and_is_reported(monkeypatch):
    monkeypatch.setattr(x, "MAX_CHARS", 18)
    monkeypatch.setattr(x, "native_blocks", lambda doc, n: x.assemble([("ab", {})], None))
    out = x.extract_pdf(fixture("Hello", "Hello", "Hello"))
    assert out["partial"]
    assert [p["outputs"]["pypdf"]["status"] for p in out["pages"]] == ["ok", "failed", "failed"]
    assert all(p["outputs"]["pymupdf"]["text"] == "ab" for p in out["pages"])
    assert out["errors"] == {"pypdf": "ReaderCharacterLimit"}


def test_selected_inputs_and_renaming_do_not_route_readers(monkeypatch):
    calls = []
    def build(name):
        def fake(src, n):
            calls.append((name, n))
            return x.assemble([(name, {})], None)
        return fake, {"fake": True}
    monkeypatch.setattr(models, "build", build)
    raw = fixture("hello", None, "third")
    results = x.extract_pdf(raw, readers=["rapidocr", "docling"], pages=[2, 1])
    assert calls == [(r, n) for n in (2, 1) for r in ("rapidocr", "docling")]
    assert len(results["pages"]) == 2 and not results["partial"]
    assert all(p["comparisons"][0]["exact"] is False for p in results["pages"])


def test_evidence_audit_detects_span_and_text_tampering():
    from benchmark.phase25b.audit import evidence
    data = x.assemble([("same", {}), ("same", {})], None)
    assert evidence(data)["fragments"] == 2
    data["spans"][1]["start"] = 0
    with pytest.raises(AssertionError):
        evidence(data)
    data["spans"][1]["start"] = 5
    data["text"] = "same\nedit"
    with pytest.raises(AssertionError):
        evidence(data)


def test_different_source_identity_is_preserved():
    first, second = (x.extract_pdf(fixture(text)) for text in ("A", "B"))
    assert first["sha256"] != second["sha256"]
    for name in x.NATIVE:
        assert first["pages"][0]["outputs"][name]["sha256"] != second["pages"][0]["outputs"][name]["sha256"]

def test_inspection_cross_check_preserves_unknown_and_rejects_stale_identity():
    from services.inspection import capture_source
    from services.extraction.inventory import check_inventory
    raw = fixture(None, "native")
    inventory = capture_source(raw)
    result = x.extract_pdf(raw, pages=[2])
    row, = check_inventory(inventory, result)
    assert row["page"] == 2 and row["nonspace_delta"] == {"pypdf": 0, "pymupdf": 0}
    inventory["pages"][1]["pypdf_nonspace"] = None
    assert check_inventory(inventory, result)[0]["nonspace_delta"]["pypdf"] is None
    with pytest.raises(ValueError, match="Source identity"):
        check_inventory(inventory, x.extract_pdf(fixture("different")))
    with pytest.raises(ValueError, match="page sequence"):
        check_inventory(inventory, dict(result, aligned=False))
    with pytest.raises(ValueError, match="Reader versions"):
        check_inventory(inventory, dict(result, versions=dict(result["versions"], pypdf="other")))
    with pytest.raises(ValueError, match="Invalid inventory order"):
        check_inventory(dict(inventory, pages=inventory["pages"][::-1]), result)
