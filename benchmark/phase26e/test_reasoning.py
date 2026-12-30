"""Regression tests for paired input integrity, missing outputs and strict scoring."""
from copy import deepcopy
import json

import pytest

from benchmark.phase26b.task import digest
from benchmark.phase26e.audit import (ALL, ARMS, HERE, audit, check_row, grade, read,
                                      records, transitions, validate_manifest)
from benchmark.phase26e.inputs import structure
from benchmark.phase26e.run import MODEL, message, payload


def test_original_characters_including_whitespace_and_repeated_fields():
    s = "A must pay, then file. "
    parts = structure(s, {digest(s.encode()): [["actor", 2], ["action", 12], ["action", len(s)]]})
    assert [next(iter(v)) for v in parts] == ["actor", "action", "action"]
    assert "".join(next(iter(v.values())) for v in parts) == s


@pytest.mark.parametrize("invalid", [[["action", 1]], [["answer", 2]], [["scope", 3]],
                                   [["actor", 1], ["actor", 1]], [["scope", True]]])
def test_field_drift_detected(invalid):
    with pytest.raises(ValueError):
        structure("ab", {digest(b"ab"): invalid})


def test_models_share_prompt_and_response_contract():
    messages = message({"12": "Source words"}, {"claim1": "Target words"})
    hosted = payload(MODEL, messages)
    for m in ALL[:-1]:
        local = payload(m, messages)
        assert hosted["messages"] == local["messages"]
        assert hosted["response_format"]["json_schema"]["schema"] == local["format"]
        assert hosted["max_completion_tokens"] == local["options"]["num_predict"]
        assert not local["think"] and hosted["reasoning_effort"] == "none"


def test_reference_grouping_and_nonleakage():
    docs = read("manifest.json")
    validate_manifest(docs)
    for doc in docs:
        union = set().union(*(s["spans"] for s in doc["reference"].values()))
        assert set(doc["arms"]["B"]["available"]) == set(doc["arms"]["C"]["available"]) == union
        assert union < set(doc["arms"]["A"]["available"])


@pytest.mark.parametrize("fault", ["order", "reference", "span", "document"])
def test_reject_altered_design(fault):
    docs = read("manifest.json")
    if fault == "order":
        docs[0]["order"] = docs[1]["order"]
    if fault == "reference":
        docs[0]["reference"].pop("claim2")
    if fault == "span":
        docs[0]["arms"]["C"]["available"].append(900)
    if fault == "document":
        docs[0]["source"] = docs[1]["source"]
    with pytest.raises(ValueError):
        validate_manifest(docs)


def fixture():
    doc = read("manifest.json")[0]
    answers = {k: {f: ref[f] for f in ("relation", "spans")} for k, ref in doc["reference"].items()}
    return doc, answers


def result(doc, answers, **changes):
    row = dict(status=200, done_reason="stop", raw=json.dumps(answers))
    row.update(changes)
    return grade(row, doc, "B")


def test_relation_does_not_erase_bad_citation():
    doc, answers = fixture()
    ref = next(a for a in answers.values() if a["spans"])
    outside = next(iter(set(doc["arms"]["A"]["available"]) - set(doc["arms"]["B"]["available"])))
    ref["spans"] = ref["spans"] + [outside]
    s = result(doc, answers)
    assert sum(v["correct"] for v in s.values()) == 3
    assert sum(v["strict"] for v in s.values()) == 2
    assert any(v["invalid_ids"] == [outside] for v in s.values())


def test_correct_citation_does_not_erase_false_support():
    doc, answers = fixture()
    before = result(doc, answers)
    next(a for a in answers.values() if a["relation"] == "Contradiction")["relation"] = "Entailment"
    after = result(doc, answers)
    assert len(transitions(before, after)["lost"]) == len(transitions(after, before)["gained"]) == 1
    issue = next(v for v in after.values() if not v["correct"])
    assert issue["issue"] == "false_support" and issue["evidence"]["strict"]


@pytest.mark.parametrize("changes", [{"done_reason": "length"}, {"error": "timeout"}, {"status": 429},
                                     {"raw": "broken"}, {"raw": '{"claim1": {}, "claim1": {}}'}])
def test_failed_call_retains_three_claims(changes):
    doc, answers = fixture()
    failed = result(doc, answers, **changes)
    assert len(failed) == 3 and all(not v["valid"] for v in failed.values())
    assert len(transitions(result(doc, answers), failed)["invalid"]) == 3


def test_missing_claim_cannot_win_on_unmentioned():
    doc, answers = fixture()
    answers.pop(next(k for k, v in answers.items() if v["relation"] == "NotMentioned"))
    scored = result(doc, answers)
    assert len(scored) == 3 and sum(v["strict"] for v in scored.values()) == 2


def test_archive():
    rows = records(HERE / "responses.jsonl")
    report = audit(rows)
    assert report == read("results.json")
    for m in ALL:
        for arm in ARMS:
            stats = report[m]["summary"][arm]
            assert stats["n"] == 18 and stats["evidence_claims"] == 12
        for pair in report[m]["pairs"].values():
            assert sum(map(len, pair.values())) == 18
    with pytest.raises(ValueError):
        audit(rows[:-1])
    bad = deepcopy(rows[0])
    bad["request_hash"] = "different"
    with pytest.raises(ValueError):
        check_row(bad, ALL[0], read("manifest.json")[0], "A")
