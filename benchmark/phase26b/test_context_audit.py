"""Checks for scoring failures and preservation of the complete recorded experiment."""
import json
import pytest
from benchmark.phase26b.audit import audit, decode, summary
from benchmark.phase26b.task import HERE, compare, read, valid


def sample():
    return {"first": 10, "last": 14, "gold": {"evidence": [1, 2, 4], "conditions": [1], "exceptions": [4]}}


def test_partial_includes_wrong_line_and_invents_an_id():
    result = compare(sample(), dict(evidence=[1, 2, 3, 7], conditions=[1], exceptions=[]))
    assert result["evidence"]["missing"] == [4]
    assert result["evidence"]["extra"] == [3, 7]
    assert result["evidence"]["invented"] == [7]
    assert result["exceptions"]["missing"] == [4]
    assert result["conditions"]["exact"] and not result["complete"]


def test_role_error_even_if_full_quote_present():
    result = compare(sample(), dict(evidence=[1, 2, 4], conditions=[4], exceptions=[1]))
    assert result["evidence"]["exact"] and not result["complete"]
    assert not result["conditions"]["hit"] and not result["exceptions"]["hit"]


def test_sets_and_overlap():
    result = compare(sample(), dict(evidence=[4, 2, 1, 2], conditions=[1], exceptions=[4]))
    assert result["complete"] and result["evidence"]["hit"] == 3


@pytest.mark.parametrize("answer", [None, [], {}, {"evidence": [1]},
    dict(evidence=["1"], conditions=[], exceptions=[]),
    dict(evidence=[True], conditions=[], exceptions=[]),
    dict(evidence=[1], conditions=[], exceptions=[], commentary="test")])
def test_invalid(answer):
    assert not valid(answer)
    result = compare(sample(), answer)
    assert result["invalid"] and not result["complete"]
    assert result["evidence"]["missing"] == [1, 2, 4]


def test_truncated_and_malformed():
    assert decode(dict(done_reason="length", raw=json.dumps(sample()["gold"]))) is None
    assert decode(dict(done_reason="stop", raw="not JSON")) is None
    assert decode(dict(error="timeout")) is None


def test_empty_reference_role():
    case = sample()
    case["gold"]["exceptions"] = []
    result = summary([compare(case, case["gold"]), compare(case, None)])
    assert result["exceptions"]["exact"] == 1 and result["complete"] == 1
    assert result["evidence"]["required"] == 6


def responses():
    return [json.loads(line) for line in (HERE / "responses.jsonl").read_bytes().splitlines()]


def test_full_recount():
    assert audit(responses()) == read("results.json")


def test_dropped_row_detected():
    with pytest.raises(AssertionError):
        audit(responses()[:-1])


def test_mismatched_input_detected():
    rows = responses()
    rows[2]["input"] = "wrong"
    with pytest.raises(AssertionError):
        audit(rows)
