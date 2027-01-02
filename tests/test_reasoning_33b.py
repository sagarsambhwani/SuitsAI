"""Focused unit tests for Phase 33B reasoning service & deterministic verifier."""
from pathlib import Path

from services.impact.catalogue import DocumentCatalogue
from services.reasoning import assess_compliance, verify_finding


class _FakeClient:
    def __init__(self, reply):
        self.reply = reply

    def call_json(self, system, user, schema, *, max_tokens=2000):
        return self.reply


def _node(nid, kind, text):
    return {
        "id": nid, "kind": kind, "label": nid, "title": text[:40], "pages": [1],
        "section_path": [], "parent_id": None, "bbox": [0, 0, 100, 20],
        "method": "native_text", "ocr_confidence": None, "is_metadata_header": False,
        "text": text, "original_text": text, "spans": [],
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


def test_verifier_catches_role_swap_day_unit_and_contradiction():
    reg_map = {"R:r1:N001": {"text": "Zero liability within 5 calendar days unless customer is negligent. Cap ₹50,000."}}
    pol_map = {"P:p1:N001": {"text": "Zero liability within 3 working days."}}

    swapped = {
        "verdict": "gap",
        "applicability_status": "applicable",
        "reg_evidence_ids": ["P:p1:N001"],
        "policy_evidence_ids": ["R:r1:N001"],
        "proposed_amendment": None,
    }
    swap_codes = {fl["code"] for fl in verify_finding(swapped, reg_map, pol_map, [])}
    assert "role_swap" in swap_codes
    assert "gap_without_policy_evidence" in swap_codes

    bad_draft = {
        "verdict": "gap",
        "applicability_status": "applicable",
        "reg_evidence_ids": ["R:r1:N001"],
        "policy_evidence_ids": ["P:p1:N001"],
        "proposed_amendment": {
            "discrepancy_explanation": "Mismatch",
            "proposed_wording": "Customer has zero liability and entire loss within 5 working days.",
            "qualifications_exceptions": [],
        },
    }
    codes = {fl["code"] for fl in verify_finding(bad_draft, reg_map, pol_map, [])}
    assert "day_unit_mismatch_in_draft" in codes
    assert "missing_qualification_in_draft" in codes
    assert "contradictory_draft_wording" in codes


def test_verifier_flags_amendment_on_non_gap_and_gap_without_policy():
    reg_map = {"R:r1:N001": {"text": "Reverse within 5 calendar days."}}
    pol_map = {}
    f1 = {
        "verdict": "gap", "applicability_status": "applicable",
        "reg_evidence_ids": ["R:r1:N001"], "policy_evidence_ids": [],
        "proposed_amendment": {"discrepancy_explanation": "x", "proposed_wording": "5 working days", "qualifications_exceptions": []},
    }
    codes1 = {fl["code"] for fl in verify_finding(f1, reg_map, pol_map, [])}
    assert "gap_without_policy_evidence" in codes1
    assert "day_unit_mismatch_in_draft" in codes1

    f2 = {
        "verdict": "aligned", "applicability_status": "applicable",
        "reg_evidence_ids": ["R:r1:N001"], "policy_evidence_ids": [],
        "proposed_amendment": {"discrepancy_explanation": "x", "proposed_wording": "x", "qualifications_exceptions": []},
    }
    assert "amendment_on_non_gap" in {fl["code"] for fl in verify_finding(f2, reg_map, pol_map, [])}


def test_assess_compliance_resolves_quotes_programmatically(tmp_path: Path):
    with DocumentCatalogue(tmp_path / "cat.db") as cat:
        cat.index_canonical(*_doc("r1", [_node("r1:N001", "clause", "Within 5 calendar days, zero liability.")]), doc_type="regulation", institution="RBI")
        cat.index_canonical(*_doc("p1", [_node("p1:N001", "clause", "Within 3 working days, zero liability.")]), doc_type="policy", institution="Bank A")
        fake = _FakeClient({
            "findings": [{
                "duty_summary": "Zero liability window",
                "verdict": "gap",
                "applicability_status": "applicable",
                "explanation": "3 working days differs from 5 calendar days.",
                "reg_evidence_ids": ["R:r1:N001"],
                "policy_evidence_ids": ["P:p1:N001"],
                "comparison": {
                    "actor": {"reg": "bank", "policy": "bank", "status": "match"},
                    "action": {"reg": "zero liability", "policy": "zero liability", "status": "match"},
                    "object_beneficiary": {"reg": "customer", "policy": "customer", "status": "match"},
                    "trigger": {"reg": "occurrence", "policy": "communication", "status": "diff"},
                    "scope_applicability": {"reg": "", "policy": "", "status": "na"},
                    "deadline_unit_origin": {"reg": "5 calendar days", "policy": "3 working days", "status": "diff"},
                    "amounts_percentages_currency": {"reg": "", "policy": "", "status": "na"},
                    "conditions_exceptions": {"reg": "", "policy": "", "status": "na"},
                },
                "proposed_amendment": {
                    "discrepancy_explanation": "Align day count and unit.",
                    "proposed_wording": "Within 5 calendar days from occurrence, zero liability applies.",
                    "qualifications_exceptions": [],
                },
            }]
        })
        res = assess_compliance(cat, "r1:N001", "p1", ["p1:N001"], fake)
        assert res["pair_verdict"] == "gap"
        assert res["findings"][0]["resolved_reg_quotes"][0]["quote"] == "Within 5 calendar days, zero liability."
        assert res["findings"][0]["resolved_policy_quotes"][0]["quote"] == "Within 3 working days, zero liability."
        assert res["findings"][0]["verification_flags"] == []
