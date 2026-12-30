import json

import httpx
import pytest

from benchmark.phase26b.task import FIELDS
from benchmark.phase26groq.run import request
from benchmark.phase26c.audit import audit, load_rows, mapping, score
from benchmark.phase26c.run import HERE, REVIEWER, answer, prompt, read, review_call


def test_adapter_preserves_old_prompt_and_changes_only_input_units_for_new_arms():
    focus = "Fees"
    lines = ["Fees apply", "unless waived.", "Contact us."]
    paras = ["Fees apply unless waived.", "Contact us."]
    original = prompt("lines", "all", focus, lines, paras)
    assert original == request(focus, lines)
    combined = prompt("paragraphs", "all", focus, lines, paras)
    for field in FIELDS:
        single = prompt("separate", field, focus, lines, paras)
        assert single["messages"][1] == combined["messages"][1]
        schema = single["response_format"]["json_schema"]["schema"]
        assert schema["required"] == [field]
    assert original == request(focus, lines)


def test_reviewer_pinning_and_redaction():
    meta = dict(model=REVIEWER, field="all")
    payload = dict(model=REVIEWER)
    for returned in [REVIEWER, "unexpected"]:
        reply = dict(model=returned, usage=dict(prompt_tokens=15, completion_tokens=25),
                     choices=[dict(finish_reason="stop", message=dict(
                         content='{"evidence":[1],"conditions":[],"exceptions":[]}', reasoning="private"))])
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=reply))
        with httpx.Client(transport=transport) as client:
            row = review_call(client, meta, payload)
        assert "private" not in json.dumps(row)
        assert bool(answer(row)) == (returned == REVIEWER)


@pytest.mark.parametrize("raw", ['{"exceptions":[true]}', '{"exceptions":[1.0]}',
                                  '{"conditions":[]}', '{"exceptions":[],"extra":[]}', '[]'])
def test_role_schema(raw):
    assert not answer(dict(field="exceptions", raw=raw, done_reason="stop"))
    assert not answer(dict(field="exceptions", raw='{"exceptions":[]}', done_reason="length"))


CASE = dict(first=12, ends=[13, 16, 17])
REFERENCE = dict(evidence=[1, 2], conditions=[2], exceptions=[])


def test_touched_paragraph_can_hide_missing_lines():
    prediction = dict(evidence=[1, 4], conditions=[5], exceptions=[])
    assert mapping(CASE) == {1: 1, 2: 1, 3: 2, 4: 2, 5: 2, 6: 3}
    result = score(CASE, "lines", prediction, REFERENCE)
    assert result["exact"] and not result["full_text_exact"]
    assert result["missing_lines"] == 3
    assert score(CASE, "paragraphs", REFERENCE, REFERENCE)["full_text_exact"]


def test_extra_invalid_ids_never_help():
    for arm, ids in [("lines", [1, 2, 3, 4, 5, 7]), ("paragraphs", [1, 2, 4])]:
        pred = dict(REFERENCE, evidence=ids)
        result = score(CASE, arm, pred, REFERENCE)
        assert not result["exact"] and not result["full_text_exact"]
        assert result["roles"]["evidence"]["invented"] == [ids[-1]]


def test_missing_role_fails_even_if_reference_empty():
    result = score(CASE, "separate", dict(evidence=[1, 2], conditions=[2]), REFERENCE)
    assert not result["exact"]
    assert result["roles"]["exceptions"]["invalid"]
    assert result["roles"]["conditions"]["exact"]


def test_archive():
    rows = load_rows(HERE / "responses.jsonl")
    result = audit(rows)
    assert result == read("results.json")
    assert all(s["n"] == 8 for s in result["primary"].values())
    assert len(result["review"]["unavailable"]) + result["review"]["second_on_reviewed"]["lines"]["n"] == 8


@pytest.mark.parametrize("fault", ["hash", "order", "missing", "repeat"])
def test_manifest_is_enforced(fault):
    rows = load_rows(HERE / "responses.jsonl")
    if fault == "hash":
        rows[-1]["request_hash"] = "changed"
    if fault == "order":
        rows[5], rows[6] = rows[6], rows[5]
    if fault == "missing":
        rows.pop()
    if fault == "repeat":
        rows[10] = rows[9]
    with pytest.raises(AssertionError):
        audit(rows)
