"""Synthetic controls have no issuer, regulatory vocabulary or source fixture dependency."""
import hashlib
import json
import sys
from io import BytesIO

import pymupdf
import pypdf
import pytest

from services import inspection
from services.inspection.__main__ import main


def make_pdf(*kinds, word="kestrel", angle=0):
    with pymupdf.open() as doc:
        for kind in kinds:
            page = doc.new_page(width=420, height=540)
            if kind in {"native", "mixed", "overlay"}:
                page.insert_text((35, 50 if kind != "overlay" else 180), word)
            if kind in {"image", "mixed", "overlay"}:
                pix = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 24, 24), False)
                pix.clear_with(80)
                page.insert_image((25, 115, 225, 315), pixmap=pix)
            if kind == "vector":
                page.draw_line((10, 10), (120, 220))
            if kind == "grid":
                for k in range(3):
                    page.draw_line((50 + k * 100, 200), (50 + k * 100, 300))
                    page.draw_line((50, 200 + k * 50), (250, 200 + k * 50))
                for i in range(4):
                    page.insert_text((65 + (i % 2) * 100, 225 + (i // 2) * 50), word)
            page.set_rotation(angle)
        return doc.tobytes()


def test_inventory_is_page_local_and_content_free():
    raw = make_pdf("native", "blank", "image", "vector", "mixed", "overlay")
    result = inspection.capture_source(raw)
    assert result["sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["page_counts"] == {"pypdf": 6, "pymupdf": 6}
    assert not result["partial"]
    assert "kestrel" not in json.dumps(result, allow_nan=False)
    assert [p["page"] for p in result["pages"]] == list(range(1, 7))
    native, blank, image, vector, mixed, overlay = result["pages"]
    assert native["pypdf_nonspace"] == native["pymupdf_nonspace"] == 7
    assert native["difference"]["same_sequence"]
    assert native["text_boxes"] and not native["images"]
    assert blank["marks"] == {} and blank["pypdf_chars"] == 0
    assert image["images"][0]["box"] == [25, 115, 225, 315]
    assert image["images"][0]["overlaps_text"] is False
    assert image["pypdf_nonspace"] == image["pymupdf_nonspace"] == 0
    assert vector["marks"]["stroke-path"] and not vector["images"]
    assert mixed["text_boxes"] and mixed["images"][0]["overlaps_text"] is False
    assert overlay["images"][0]["overlaps_text"] is True


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
@pytest.mark.parametrize("word", ["field", "ocean"])
def test_geometry_does_not_depend_on_words_or_display_rotation(angle, word):
    page = inspection.capture_source(make_pdf("grid", angle=angle, word=word))["pages"][0]
    assert page["rotation"] == angle
    assert page["bounds"] == [0, 0, 420, 540]
    assert page["tables"] == [{"box": [50, 200, 250, 300], "rows": 2, "columns": 2}]


def test_page_order_changes_only_page_identity():
    a = inspection.capture_source(make_pdf("native", "image"))["pages"]
    b = inspection.capture_source(make_pdf("image", "native"))["pages"]
    for left, right in zip(a, reversed(b)):
        assert {**left, "page": right["page"]} == right


def test_unavailable_detector_retains_other_measurements(monkeypatch):
    monkeypatch.setattr(pymupdf.Page, "find_tables", lambda self: None)
    result = inspection.capture_source(make_pdf("native"))
    page = result["pages"][0]
    assert result["partial"] and page["tables"] is None
    assert page["errors"] == {"tables": "RuntimeError"} and page["text_boxes"]


def test_missing_text_does_not_become_zero_or_false(monkeypatch):
    def fail(page):
        raise RuntimeError("PRIVATE PAYLOAD")
    monkeypatch.setattr(inspection, "_text", fail)
    result = inspection.capture_source(make_pdf("overlay"))
    page = result["pages"][0]
    assert "PRIVATE PAYLOAD" not in json.dumps(result)
    assert result["partial"] and page["pymupdf_nonspace"] is None
    assert page["images"][0]["overlaps_text"] is None
    assert page["difference"] is None and page["pypdf_nonspace"] == 7


def test_missing_reader_and_mismatched_page_counts(monkeypatch):
    raw = make_pdf("native", "blank")
    read = pypdf.PdfReader
    def fail(*args):
        raise ValueError
    monkeypatch.setattr(pypdf, "PdfReader", fail)
    partial = inspection.capture_source(raw)
    assert partial["partial"] and len(partial["pages"]) == 2
    assert all(p["pypdf_nonspace"] is None for p in partial["pages"])
    monkeypatch.setattr(pypdf, "PdfReader", lambda f: read(BytesIO(make_pdf("native"))))
    mismatch = inspection.capture_source(raw)
    assert mismatch["errors"]["page_count"] and len(mismatch["pages"]) == 2
    assert all(p["difference"] is None for p in mismatch["pages"])


def test_character_counts_are_not_a_completeness_claim(monkeypatch):
    original = inspection._text
    def shuffled(page):
        text, boxes, lines = original(page)
        return text[::-1], boxes, lines
    monkeypatch.setattr(inspection, "_text", shuffled)
    result = inspection.capture_source(make_pdf("native"))
    assert result["pages"][0]["difference"] == {
        "same_sequence": False, "pypdf_only": 0, "pymupdf_only": 0}


def test_reject_empty_invalid_encrypted_or_oversized_files():
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("test-only")
    encrypted = BytesIO()
    writer.write(encrypted)
    for data in (b"", b"bad", b"%PDF-damaged", encrypted.getvalue(),
                 b"%PDF-" + bytes(inspection.MAX_BYTES), make_pdf(*(["blank"] * 201))):
        with pytest.raises(ValueError):
            inspection.capture_source(data)


def test_cli_is_filename_independent_and_refuses_overwrite(tmp_path, monkeypatch):
    reports = []
    raw = make_pdf("native")
    for name in ["example.pdf", "random.bin"]:
        src, out = tmp_path / name, tmp_path / (name + ".json")
        src.write_bytes(raw)
        monkeypatch.setattr(sys, "argv", ["inspection", str(src), str(out)])
        main()
        reports.append(out.read_bytes())
        with pytest.raises(SystemExit) as error:
            main()
        assert error.value.code == 2 and out.read_bytes() == reports[-1]
    assert reports[0] == reports[1]
