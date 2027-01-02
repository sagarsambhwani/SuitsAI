"""Focused unit tests for services.impact (Phase 32A)."""
from pathlib import Path

from services.impact import DocumentCatalogue, discover_clause_impacts, discover_policy_impacts, ensure_embeddings


class _StubModels:
    embedder = "stub-embed"

    async def embed(self, items):
        vecs = []
        for s in items:
            sl = s.lower()
            v = [
                1.0 if ("reversal" in sl or "liability" in sl or "fraud" in sl) else 0.0,
                1.0 if ("disclosure" in sl or "governance" in sl or "board" in sl) else 0.0,
                1.0 if ("credit" in sl or "card" in sl) else 0.0,
                0.01,
            ]
            vecs.append(v)
        return vecs


def _make_doc(key, filename, title, nodes, edges=None):
    return (
        {
            "doc_key": key,
            "file": filename,
            "sha256": key * 8,
            "pages": 2,
            "cache_identity": {"reconstruction_version": "1.0.0"},
            "ocr_ran_pages": [],
            "warnings": [],
            "nodes": nodes,
        },
        {"edges": edges or []},
    )


def test_catalogue_preserves_unknown_metadata_and_ignores_filename(tmp_path: Path):
    canon, graph = _make_doc(
        "p_unk",
        "State_Bank_2026_Compensation_Policy.pdf",  # Filename must NOT be used to guess institution!
        "",
        [{"id": "p_unk:N001", "kind": "paragraph", "label": None, "title": "", "pages": [1],
          "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20], "method": "native_text",
          "ocr_confidence": None, "is_metadata_header": False, "text": "Plain clause text.",
          "original_text": "Plain clause text.", "spans": []}],
    )
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        meta = cat.index_canonical(canon, graph, doc_type="policy")
        assert meta["institution"] == "unknown"
        assert meta["institution_source"] == "unknown"
        assert meta["title"] == "unknown"
        assert meta["publication_date"] is None
        assert meta["version"] is None


def test_four_methods_and_structural_expansion(tmp_path: Path):
    reg_c, reg_g = _make_doc(
        "r1", "reg.pdf", "Fraud Liability Directions",
        [{"id": "r1:N001", "kind": "clause", "label": "1", "title": "1: Zero liability", "pages": [1],
          "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20], "method": "native_text",
          "ocr_confidence": None, "is_metadata_header": False,
          "text": "Customer has zero liability and reversal for fraudulent transaction.",
          "original_text": "Customer has zero liability and reversal for fraudulent transaction.", "spans": []}],
    )
    p1_c, p1_g = _make_doc(
        "p1", "p1.pdf", "Customer Protection Policy",
        [
            {"id": "p1:N001", "kind": "clause", "label": "4", "title": "4: Liability", "pages": [1],
             "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20], "method": "native_text",
             "ocr_confidence": None, "is_metadata_header": False,
             "text": "Zero liability and shadow reversal for fraud within 10 working days. See Annex I.",
             "original_text": "Zero liability and shadow reversal for fraud within 10 working days. See Annex I.", "spans": []},
            {"id": "p1:N002", "kind": "heading", "label": "Annex I", "title": "Annex I: Schedule", "pages": [2],
             "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20], "method": "native_text",
             "ocr_confidence": None, "is_metadata_header": False,
             "text": "Schedule of operational steps.", "original_text": "Schedule of operational steps.", "spans": []},
        ],
        edges=[{"from": "p1:N001", "to": "p1:N002", "type": "REFERENCES", "ref_text": "Annex I", "ref_kind": "annex"}],
    )
    p2_c, p2_g = _make_doc(
        "p2", "p2.pdf", "Board Disclosure Policy",
        [{"id": "p2:N001", "kind": "clause", "label": "1", "title": "1: Governance", "pages": [1],
          "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20], "method": "native_text",
          "ocr_confidence": None, "is_metadata_header": False,
          "text": "Board disclosure governance framework.", "original_text": "Board disclosure governance framework.", "spans": []}],
    )
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(reg_c, reg_g, doc_type="regulation", institution="RBI")
        cat.index_canonical(p1_c, p1_g, doc_type="policy", institution="Bank A")
        cat.index_canonical(p2_c, p2_g, doc_type="policy", institution="Bank B")

        stub = _StubModels()
        # Verify embedding caching inside SQLite
        assert ensure_embeddings(cat, ["p1", "p2"], models=stub) == 3
        assert ensure_embeddings(cat, ["p1", "p2"], models=stub) == 0

        doc_vecs = {
            "p1:N001": (1.0, 0.0, 0.0, 0.01),
            "p1:N002": (0.0, 0.0, 0.0, 0.01),
            "p2:N001": (0.0, 1.0, 0.0, 0.01),
        }
        for method in ("bm25", "hierarchy", "semantic", "hybrid_graph"):
            pol = discover_policy_impacts(
                cat, "r1", ["p1", "p2"], method=method,
                query_vecs={"r1": (1.0, 0.0, 0.0, 0.01)}, doc_vecs=doc_vecs,
            )
            assert pol["candidates"][0]["doc_key"] == "p1"
            assert pol["candidates"][0]["kind"] == "policy_impact_candidate_not_legal_verdict"

            sec = discover_clause_impacts(
                cat, "r1:N001", ["p1", "p2"], method=method, limit=5,
                query_vecs={"r1:N001": (1.0, 0.0, 0.0, 0.01)}, doc_vecs=doc_vecs,
            )
            assert sec["candidates"][0]["node_id"] == "p1:N001"
            if method == "hybrid_graph":
                # Structural expansion pulls in p1:N002 via REFERENCES edge
                assert any(
                    c["node_id"] == "p1:N002" and any("REFERENCES" in r for r in c["retrieval_reasons"])
                    for c in sec["candidates"]
                )
