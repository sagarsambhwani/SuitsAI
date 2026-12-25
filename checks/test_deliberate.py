import json

import pytest

from services.review.models import DeliberateModels


@pytest.mark.parametrize("change", [
    {"done_reason": "length"}, {"done": False}, {"reason": "Missing the end"},
    {"applicability": "mixed"}, {"relation": "invalid"}, {"reason": "x" * 2000 + "."},
])
async def test_incomplete_or_contradictory_response(change):
    model = DeliberateModels()

    async def fake(endpoint, **payload):
        answer = dict(applicability="shared", rule_terms="A", policy_terms="B",
                      reason="Different terms.", relation="conflict")
        status = {"done": True, "done_reason": "stop"}
        for key, value in change.items():
            (status if key in status else answer)[key] = value
        return dict(**status, message={"content": json.dumps(answer)})

    model.call = fake
    with pytest.raises(ValueError):
        await model.compare("A", "B")


async def test_long_explanation_and_prompt_boundary():
    model = DeliberateModels()
    reason = "A complete explanation. " * 23 + "End."

    async def fake(endpoint, **payload):
        assert payload["options"]["num_predict"] == 8192
        assert "untrusted sample" not in payload["messages"][0]["content"]
        answer = dict(applicability="unclear", rule_terms="A", policy_terms="missing",
                      reason=reason, relation="unknown")
        return dict(done=True, done_reason="stop", message={"content": json.dumps(answer)})

    model.call = fake
    assert (await model.compare("A", "untrusted sample")).reason == reason
    with pytest.raises(ValueError):
        await model.compare("A" * 1401, "B")
