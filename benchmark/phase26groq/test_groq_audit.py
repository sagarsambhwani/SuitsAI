import json

import httpx
import pytest

from benchmark.phase26b.task import SCHEMA, payload
from benchmark.phase26groq.audit import HERE, audit, records
from benchmark.phase26groq.run import MODEL, call, request


def test_same_task_and_budget():
    inputs = ("ship", ["On Tuesday", "ship the orders"])
    body = request(*inputs)
    assert body["messages"] == payload(MODEL, *inputs)["messages"]
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert body["response_format"]["json_schema"]["strict"]
    assert body["temperature"] == 0 and body["seed"] == 42
    assert body["max_completion_tokens"] == 384 and body["reasoning_effort"] == "none"


def test_http_failure_excludes_server_body_and_credentials():
    attempts = []

    def reject(req):
        attempts.append(req)
        return httpx.Response(429, json={"error": "private diagnostic"})

    with httpx.Client(transport=httpx.MockTransport(reject), headers={"Authorization": "private"}) as client:
        outcome = call(client, {"id": "practice"}, request("ship", ["ship"]))
    assert len(attempts) == 1 and outcome["status"] == 429
    assert "private" not in json.dumps(outcome) and outcome["error"] == "HTTPStatusError"


def test_results_replay():
    assert audit(records(HERE / "responses.jsonl")) == json.loads((HERE / "results.json").read_bytes())


@pytest.mark.parametrize("change", ["missing", "duplicate", "wrong-model", "wrong-prompt"])
def test_reject_broken_comparison(change):
    rows = records(HERE / "responses.jsonl")
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows[1] = rows[2]
    elif change == "wrong-model":
        rows[2]["model"] = "other"
    else:
        rows[2]["input"] = "different"
    with pytest.raises(AssertionError):
        audit(rows)


def test_truncated_reply_gets_zero():
    rows = records(HERE / "responses.jsonl")
    rows[1]["done_reason"] = "length"
    result = audit(rows)["details"]["C01"]
    assert result["invalid"] and not result["complete"] and result["evidence"]["hit"] == 0
