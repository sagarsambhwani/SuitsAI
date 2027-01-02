"""Focused unit & integration tests for services.reconstruction (Phase 31D)."""
import asyncio
from pathlib import Path

import pymupdf

from services.reconstruction import (
    DEFAULT_CONFIG,
    RECONSTRUCTION_VERSION,
    cache_identity,
    reconstruct_document,
    reconstruct_document_async,
)
from services.reconstruction.engine import (
    _build_warnings,
    deduplicate_ocr_margin_lines,
    line_inside_table,
    resolve_references,
)


def _make_sample_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_text((50, 60), "1. Scope and Definitions", fontsize=14)
    pg.insert_text(
        (50, 95),
        "2. Cooperative bank means a bank as defined in clause (cci) of Section 5 read with Section 56 of the Banking Regulation Act, 1949.",
        fontsize=10,
    )
    pg.insert_text((50, 130), "4. Timeline: Settlement shall complete within 30 days.", fontsize=10)
    pg.insert_text((50, 155), "5. Exception: Does not apply to exempt accounts.", fontsize=10)
    pg.insert_text((50, 180), "6. See paragraph 4 for the settlement timeline and Annexure I.", fontsize=10)
    pg.insert_text((50, 210), "56. Residual clause text.", fontsize=10)
    pg.insert_text((50, 240), "Annexure I", fontsize=12)
    pg.insert_text((50, 260), "Supporting annexure text.", fontsize=10)
    doc.save(str(path))
    doc.close()
    return path


def test_line_inside_table_preserves_adjacent_prose():
    table_bbox = [100.0, 200.0, 500.0, 300.0]
    inside_line = [120.0, 220.0, 400.0, 235.0]
    touching_below = [90.0, 298.5, 500.0, 314.0]  # touches border by 1.5 pt only
    far_below = [90.0, 330.0, 500.0, 345.0]

    assert line_inside_table(inside_line, [table_bbox], 0.60) is True
    assert line_inside_table(touching_below, [table_bbox], 0.60) is False
    assert line_inside_table(far_below, [table_bbox], 0.60) is False


def test_external_statutory_refs_never_link_internal_clauses():
    nodes = [
        {
            "id": "d:N001", "kind": "clause", "label": "2", "title": "2: def", "pages": [1],
            "text": "Cooperative bank as in clause (cci) of Section 5 read with Section 56 of the Banking Regulation Act, 1949.",
        },
        {"id": "d:N002", "kind": "clause", "label": "5", "title": "5: misc", "pages": [1], "text": "5. Words and expressions."},
        {"id": "d:N003", "kind": "clause", "label": "56", "title": "56: penalty", "pages": [1], "text": "56. Violations."},
        {"id": "d:N004", "kind": "clause", "label": "10", "title": "10: ref", "pages": [1], "text": "As per paragraph 5, see Annex I."},
        {"id": "d:N005", "kind": "heading", "label": "Annex I", "title": "Annex I", "pages": [2], "text": "Annex I"},
        {"id": "d:N006", "kind": "clause", "label": "99", "title": "99: ambig", "pages": [2], "text": "See paragraph 7."},
        {"id": "d:N007", "kind": "clause", "label": "7", "title": "7: a", "pages": [2], "text": "7. First."},
        {"id": "d:N008", "kind": "clause", "label": "7", "title": "7: b", "pages": [2], "text": "7. Second."},
    ]
    edges, unresolved, external = resolve_references(nodes)
    # Only internal paragraph 5 and Annex I resolve; Section 5 and Section 56 are external.
    edge_pairs = {(e["from"], e["to"], e["ref_kind"]) for e in edges}
    assert ("d:N004", "d:N002", "paragraph") in edge_pairs
    assert ("d:N004", "d:N005", "annex") in edge_pairs
    assert not any(e["from"] == "d:N001" for e in edges)
    ext_texts = {x["ref_text"] for x in external}
    assert "Section 5" in ext_texts and "Section 56" in ext_texts
    assert any(u["ref_text"] == "paragraph 7" and u["reason"] == "ambiguous" for u in unresolved)


def test_deduplicate_ocr_margin_lines_keeps_body():
    page_heights = {1: 800.0, 2: 800.0, 3: 800.0}
    stream = []
    for p in (1, 2, 3):
        stream.append({
            "kind": "text", "page": p, "method": "rapidocr",
            "bbox": [40.0, 20.0, 500.0, 200.0],
            "text": f"Bank Policy Header Page {p} of 3\nUnique body sentence for page {p}.",
            "original_text": f"Bank Policy Header Page {p} of 3\nUnique body sentence for page {p}.",
            "line_items": [
                {"text": f"Bank Policy Header Page {p} of 3", "bbox": [40.0, 20.0, 400.0, 38.0], "confidence": 0.95},
                {"text": f"Unique body sentence for page {p}.", "bbox": [40.0, 150.0, 450.0, 170.0], "confidence": 0.98},
            ],
            "ocr_confidence": 0.96, "ocr_min_confidence": 0.95, "ocr_line_count": 2,
        })
    kept, suppressed = deduplicate_ocr_margin_lines(stream, page_heights, min_pages=3)
    assert len(suppressed) == 3
    assert len(kept) == 3
    for p, it in zip((1, 2, 3), kept):
        assert f"Unique body sentence for page {p}." in it["text"]
        assert "Bank Policy Header" not in it["text"]


def test_scanned_tables_warning_emitted():
    fake = {
        "ocr_ran_pages": [1, 2],
        "unreadable_pages": [],
        "uncertain_regions": [],
        "external_references_count": 0,
        "nodes": [{"kind": "paragraph", "method": "rapidocr"}],
    }
    warnings = _build_warnings(fake)
    assert any(w["code"] == "scanned_tables_not_extracted" and w["pages"] == [1, 2] for w in warnings)


def test_cache_reuse_invalidation_and_service_outputs(tmp_path: Path):
    pdf = _make_sample_pdf(tmp_path / "sample.pdf")
    cache_dir = tmp_path / "cache"

    res1 = reconstruct_document(pdf, doc_key="t01", cache_dir=cache_dir, enable_ocr=True)
    assert res1["cache_hit"] is False
    assert res1["quality"]["llm_calls"] == 0
    assert res1["quality"]["external_references_count"] >= 2
    assert len(res1["evidence_spans"]) > 0
    assert all(sp["pages"] and sp["bbox"] for sp in res1["evidence_spans"])
    assert (Path(res1["artifact_dir"]) / "canonical.json").is_file()
    assert (Path(res1["artifact_dir"]) / "document.md").is_file()
    assert (Path(res1["artifact_dir"]) / "graph.json").is_file()
    assert (Path(res1["artifact_dir"]) / "quality.json").is_file()

    # Exact cache hit on second call
    res2 = reconstruct_document(pdf, doc_key="t01", cache_dir=cache_dir, enable_ocr=True)
    assert res2["cache_hit"] is True
    assert res2["artifact_dir"] == res1["artifact_dir"]

    # Force bypass rebuilds without error
    res_force = reconstruct_document(pdf, doc_key="t01", cache_dir=cache_dir, enable_ocr=True, force=True)
    assert res_force["cache_hit"] is False

    # Config change invalidates cache key
    res_cfg = reconstruct_document(pdf, doc_key="t01", cache_dir=cache_dir, enable_ocr=False)
    assert res_cfg["cache_hit"] is False
    assert res_cfg["artifact_dir"] != res1["artifact_dir"]

    # Version change invalidates cache identity
    raw = pdf.read_bytes()
    id_a = cache_identity(raw, DEFAULT_CONFIG, RECONSTRUCTION_VERSION)
    id_b = cache_identity(raw, DEFAULT_CONFIG, "9.9.9")
    assert id_a["cache_key"] != id_b["cache_key"]

    # Async wrapper returns cached result cleanly
    res_async = asyncio.run(reconstruct_document_async(pdf, doc_key="t01", cache_dir=cache_dir, enable_ocr=True))
    assert res_async["cache_hit"] is True
