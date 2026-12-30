from copy import deepcopy

import pytest

from benchmark.phase26c.audit import load_rows
from benchmark.phase26d.audit import audit
from benchmark.phase26d.bank import decision_report
from benchmark.phase26d.external import HERE, read
from benchmark.phase26d.review import reconcile
from benchmark.phase26d.score import compare_sets, external_report, parse, score_claim

GOLD = {"relation": "Entailment", "spans": [1, 2], "alternatives": [[3, 4]]}


def claim(relation, spans):
    return score_claim(GOLD, dict(relation=relation, spans=spans), set(range(1, 6)))


def test_alternatives_and_strict_score_are_distinct():
    result = claim("Entailment", [4, 3])
    assert result["accepted"] and result["supported"] and not result["strict"]
    assert not claim("Entailment", [1, 4])["supported"]
    assert claim("Entailment", [1, 2, 5])["issue"] == "extra_evidence"
    assert claim("Entailment", [1, 2, 5])["supported"]
    assert not claim("Entailment", [1, 2, 5])["accepted"]
    with pytest.raises(ValueError):
        compare_sets([], [1], [[]])


def test_a_right_quote_cannot_validate_a_wrong_conclusion():
    result = claim("Contradiction", [1, 2])
    assert result["evidence"]["strict"] and not result["supported"] and not result["accepted"]
    for label, ids, reason in [("Contradiction", [2], "false_support"), ("NotMentioned", [], "unsupported_support")]:
        row = score_claim(dict(relation=label, spans=ids), dict(relation="Entailment", spans=ids), {2})
        assert not row["correct"] and row["issue"] == reason


def test_invented_and_missing_citations():
    assert claim("Entailment", [1])["issue"] == "missing_evidence"
    row = claim("Entailment", [1, 2, 900])
    assert row["invalid_ids"] == [900] and not row["supported"]
    assert score_claim(dict(relation="NotMentioned", spans=[]), None, {1})["issue"] == "missing_or_invalid"
    assert parse('{"relation":1,"relation":2}') is None


@pytest.mark.parametrize("ids", [[True, 2], ["1"], None, [1.0]])
def test_invalid_answers_fail_closed(ids):
    assert not claim("Entailment", ids)["correct"]


def test_bank_safety_counts_abstention_separately():
    rows = [dict(case="A", expected="conflict", raw="consistent", workflow="insufficient"),
            dict(case="B", expected="unknown", raw="consistent", workflow="insufficient")]
    assert decision_report(rows, "model")["counts"] == {"false_match": 1, "unsupported_match": 1}
    assert decision_report(rows, "workflow")["counts"] == {"deferred": 1, "correct": 1}


PACKET = dict(batch="abc", cases=[dict(id="A", paragraphs=["Rule", "Condition", "Other"], focus="Rule")])
CHOICE = dict(evidence=[1, 2], conditions=[2], exceptions=[])
OTHER = dict(evidence=[1, 3], conditions=[], exceptions=[3])


def reviewer(name, *options):
    return dict(batch="abc", reviewer=name, cases={"A": dict(alternatives=list(options), reason="test")})


def test_reviewer_identity_and_disagreements():
    a, b = reviewer("Alice", CHOICE), reviewer("Bob", OTHER)
    for wrong in [reviewer(" alice ", CHOICE), dict(b, batch="other"), dict(b, cases={})]:
        with pytest.raises(ValueError):
            reconcile(PACKET, a, wrong)
    assert reconcile(PACKET, a, b)["pending"] == ["A"]
    assert reconcile(PACKET, reviewer("A"), reviewer("B"))["pending"] == ["A"]
    with pytest.raises(ValueError):
        reconcile(PACKET, a, b, a)
    result = reconcile(PACKET, a, b, reviewer("C", CHOICE, OTHER))
    assert len(result["references"]["A"]) == 2 and not result["pending"]


def test_agreement_is_order_independent_and_cannot_be_overridden():
    a, b = reviewer("A", CHOICE, OTHER), reviewer("B", OTHER, CHOICE)
    assert reconcile(PACKET, a, b)["agreed"] == ["A"]
    with pytest.raises(ValueError):
        reconcile(PACKET, a, b, reviewer("C", OTHER))


@pytest.mark.parametrize("bad", [dict(CHOICE, evidence=[1]), dict(CHOICE, evidence=[2]),
                                 dict(CHOICE, evidence=[1, 2, 4]), dict(CHOICE, conditions=[True])])
def test_review_reference_boundaries(bad):
    with pytest.raises(ValueError):
        reconcile(PACKET, reviewer("A", bad), reviewer("B", CHOICE))


def test_recount_and_missing_prediction():
    rows = load_rows(HERE / "responses.jsonl")
    assert audit(rows) == read("results.json")
    missing = deepcopy(rows)
    missing[0]["raw"] = "{}"
    result = external_report(missing)["summary"]
    assert result["n"] == 32 and result["valid"] == 28
    with pytest.raises(ValueError):
        external_report(rows[:-1])
    rows[0]["request_hash"] = "changed"
    with pytest.raises(ValueError):
        external_report(rows)
