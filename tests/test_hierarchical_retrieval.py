"""Focused unit tests for Phase 32B hierarchical retrieval & catalogue fixes."""
from pathlib import Path

from services.impact import (
    DocumentCatalogue,
    build_evidence_package,
    discover_hierarchical,
)
from services.impact.catalogue import _extract_header_metadata


def _node(nid, kind, text, *, page=1, label=None, title=None, parent_id=None, section_path=None):
    return {
        "id": nid, "kind": kind, "label": label, "title": title or text[:50],
        "pages": [page], "section_path": section_path or [], "parent_id": parent_id,
        "bbox": [0, 0, 100, 20], "method": "native_text", "ocr_confidence": None,
        "is_metadata_header": False, "text": text, "original_text": text, "spans": [],
    }


def _doc(dk, fn, nodes, edges=None):
    return (
        {
            "doc_key": dk, "file": fn, "sha256": (dk * 16)[:64], "pages": 2,
            "cache_identity": {"reconstruction_version": "1.0.0"},
            "ocr_ran_pages": [], "warnings": [], "nodes": nodes,
        },
        {"edges": edges or []},
    )


def test_strict_cover_institution_rejects_prose_fragments():
    bad = {"nodes": [_node("x:N001", "paragraph", "The basic objective of the Credit Card policy of the Bank is growth.")]}
    meta_bad = _extract_header_metadata(bad)
    assert meta_bad["institution"] == "unknown"
    assert meta_bad["institution_source"] == "unknown"

    good = {"nodes": [_node("y:N001", "heading", "Customer Rights Policy"),
                      _node("y:N002", "heading", "THE NAINITAL BANK LIMITED")]}
    meta_good = _extract_header_metadata(good)
    assert "NAINITAL BANK LIMITED" in meta_good["institution"]
    assert meta_good["institution_source"] == "cover_header"


def test_version_grouping_keeps_all_versions_and_respects_bank_boundaries(tmp_path: Path):
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(*_doc("u25", "u25.pdf", [_node("u25:N001", "heading", "Disclosure Policy 2025-26")]), doc_type="policy", institution="Union Bank of India")
        cat.index_canonical(*_doc("u26", "u26.pdf", [_node("u26:N001", "heading", "Disclosure Policy 2026-27")]), doc_type="policy", institution="Union Bank of India")
        cat.index_canonical(*_doc("other", "o.pdf", [_node("other:N001", "heading", "Disclosure Policy 2026-27")]), doc_type="policy", institution="DCB Bank")
        fams = cat.refresh_metadata_and_families(doc_type="policy")
        assert len(fams) == 1
        members = next(iter(fams.values()))
        assert sorted(members) == ["u25", "u26"]
        assert cat.get_document("other")["policy_family"] is None


def test_two_stage_graph_preserves_direct_order_and_recovers_outside_stage1(tmp_path: Path):
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(
            *_doc("r1", "r.pdf", [_node("r1:N001", "clause", "Zero liability reversal for fraud within 5 days.", label="1")]),
            doc_type="regulation", institution="Reserve Bank of India",
        )
        # Policy A: 4 similar fraud nodes (would monopolize flat top-4 without round-robin!)
        pa_nodes = [
            _node("pa:N001", "heading", "Fraud Liability", label="4"),
            _node("pa:N002", "clause", "Zero liability reversal for fraud.", label="4.1", parent_id="pa:N001"),
            _node("pa:N003", "clause", "Except where customer is negligent, full liability applies.", label="4.2", parent_id="pa:N001"),
            _node("pa:N004", "clause", "Reversal timeline is 5 days for fraud.", label="4.3", parent_id="pa:N001"),
            _node("pa:N005", "clause", "Fraud reversal shadow credit.", label="4.4", parent_id="pa:N001"),
            _node("pa:N006", "table", "| Delay | Fee |\n| --- | --- |\n| 1 day | 100 |", label="Table 1"),
        ]
        pa_edges = [
            {"from": "pa:N001", "to": "pa:N002", "type": "CONTAINS"},
            {"from": "pa:N001", "to": "pa:N003", "type": "CONTAINS"},
            {"from": "pa:N002", "to": "pa:N006", "type": "REFERENCES"},
        ]
        cat.index_canonical(*_doc("pa", "pa.pdf", pa_nodes, pa_edges), doc_type="policy", institution="Bank A")
        # Policy B: concise missed-or-secondary policy with 1 exact match
        cat.index_canonical(
            *_doc("pb", "pb.pdf", [_node("pb:N001", "clause", "Zero liability fraud reversal procedure.", label="1")]),
            doc_type="policy", institution="Bank B",
        )
        # Policy C: unrelated
        cat.index_canonical(
            *_doc("pc", "pc.pdf", [_node("pc:N001", "clause", "Annual gardening leave HR policy.", label="1")]),
            doc_type="policy", institution="Bank C",
        )

        qvecs = {"r1:N001": (1.0, 0.0)}
        dvecs = {
            "pa:N001": (0.8, 0.1), "pa:N002": (1.0, 0.0), "pa:N003": (0.3, 0.5),
            "pa:N004": (0.95, 0.0), "pa:N005": (0.9, 0.0), "pa:N006": (0.2, 0.4),
            "pb:N001": (0.99, 0.0), "pc:N001": (0.0, 1.0),
        }

        r_c = discover_hierarchical(cat, "r1:N001", ["pa", "pb", "pc"], method="two_stage", limit=4, stage1_top_m=1, query_vecs=qvecs, doc_vecs=dvecs)
        r_d = discover_hierarchical(cat, "r1:N001", ["pa", "pb", "pc"], method="two_stage_graph", limit=4, stage1_top_m=1, query_vecs=qvecs, doc_vecs=dvecs)
        r_e = discover_hierarchical(cat, "r1:N001", ["pa", "pb", "pc"], method="two_stage_global_recovery", limit=4, stage1_top_m=1, query_vecs=qvecs, doc_vecs=dvecs)

        # Graph context NEVER displaces direct hits!
        assert [c["node_id"] for c in r_c["candidates"]] == [c["node_id"] for c in r_d["candidates"]]
        # Separate expanded_context captures exception sibling and referenced table
        ctx_rels = {x["relation"] for x in r_d["expanded_context"]}
        assert "exception_sibling" in ctx_rels or "referenced_table" in ctx_rels
        # Global recovery recovers pb:N001 strictly inside the same limit=4!
        assert len(r_e["candidates"]) == 4
        assert any(c["node_id"] == "pb:N001" and c["retrieval_stage"] == "global_recovery_outside_stage1" for c in r_e["candidates"])

        pkg = build_evidence_package(cat, r_e)
        assert pkg["kind"] == "evidence_package_not_legal_verdict"
        assert pkg["token_estimate"]["total_tokens"] > 0
