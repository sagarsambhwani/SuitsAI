"""Focused unit tests for Phase 33A LLM-assisted discovery & catalogue fix."""
from pathlib import Path

from services.impact.catalogue import DocumentCatalogue
from services.impact.discovery import assess_package_relevance, interpret_obligation


class _FakeClient:
    def __init__(self, reply):
        self.reply = reply

    def call_json(self, system, user, schema, *, max_tokens=1600):
        return self.reply


def _node(nid, kind, text, span_id=None):
    return {
        "id": nid, "kind": kind, "label": nid, "title": text[:40], "pages": [1],
        "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20],
        "method": "native_text", "ocr_confidence": None, "is_metadata_header": False,
        "text": text, "original_text": text,
        "spans": ([{"id": span_id, "pages": [1], "text": text, "kind": "sentence", "method": "native_text", "ocr_confidence": None}] if span_id else []),
    }


def _doc(dk, nodes):
    return (
        {
            "doc_key": dk, "file": f"{dk}.pdf", "sha256": (dk * 16)[:64], "pages": 1,
            "cache_identity": {"reconstruction_version": "1.0.0"},
            "ocr_ran_pages": [], "warnings": [], "nodes": nodes,
        },
        {"edges": []},
    )


def test_unknown_institutions_never_grouped_by_title_alone(tmp_path: Path):
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(*_doc("u1", [_node("u1:N001", "heading", "Disclosure Policy 2025-26")]), doc_type="policy", institution="unknown")
        cat.index_canonical(*_doc("u2", [_node("u2:N001", "heading", "Disclosure Policy 2026-27")]), doc_type="policy", institution="unknown")
        fams = cat.refresh_metadata_and_families(doc_type="policy")
        assert fams == {}
        assert cat.get_document("u1")["policy_family"] is None
        assert cat.get_document("u2")["policy_family"] is None


def test_interpret_and_assess_drop_hallucinated_ids(tmp_path: Path):
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(*_doc("r1", [_node("r1:N001", "clause", "Bank shall reverse within 5 days.", span_id="r1:S001")]), doc_type="regulation", institution="Reserve Bank of India")
        fake_interp = _FakeClient({
            "obligations": [{
                "duty_id": "D1", "responsible_actor": "bank", "action_type": "required",
                "action_summary": "Reverse failed transaction", "triggering_event": "failed debit",
                "conditions": [], "exceptions": [], "deadlines": ["5 days"], "amounts": [],
                "affected_policy_topics": ["auto reversal"], "evidence_required": ["TAT clause"],
                "search_queries": ["auto reversal 5 days"],
                "source_span_ids": ["r1:S001", "FAKE:S999"],
            }]
        })
        interp = interpret_obligation(cat, "r1:N001", fake_interp)
        assert interp["dropped_invalid_span_ids"] == 1
        assert interp["obligations"][0]["source_span_ids"] == ["r1:S001"]

        fake_assess = _FakeClient({
            "assessments": [
                {"evidence_id": "p1:N001", "label": "directly_relevant", "explanation": "Matches TAT."},
                {"evidence_id": "FAKE:N999", "label": "directly_relevant", "explanation": "Hallucinated."},
            ],
            "missing_evidence": ["exception clause"],
            "followup_query": "reversal exception",
        })
        pkg = {
            "policy_key": "p1", "policy_title": "Comp Policy", "toc_preview": [], "doc_warnings": [],
            "direct_evidence": [{"node_id": "p1:N001", "pages": [1], "label": "1", "text": "Reverse in 7 days."}],
            "expanded_context": [],
        }
        res = assess_package_relevance(interp, pkg, fake_assess)
        assert res["unsupported_evidence_selections"] == 1
        assert res["selected_ids"] == ["p1:N001"]
        assert res["followup_query"] == "reversal exception"
