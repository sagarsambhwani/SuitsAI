import httpx
import pytest

from benchmark.phase26groq.run import MODEL, call


@pytest.mark.parametrize("status", [200, 429])
def test_groq_quota_headers(status):
    quota = {"x-ratelimit-limit-requests": "14400",
             "x-ratelimit-limit-tokens": "18000",
             "x-ratelimit-remaining-requests": "14370",
             "x-ratelimit-remaining-tokens": "0"}
    if status == 429:
        quota["retry-after"] = "2"
    headers = {key.title(): value for key, value in quota.items()}
    headers["Set-Cookie"] = "private"
    data = dict(model=MODEL, choices=[dict(finish_reason="stop", message=dict(content="ok"))],
                usage=dict(prompt_tokens=3, completion_tokens=2))
    with httpx.Client(transport=httpx.MockTransport(
            lambda req: httpx.Response(status, headers=headers, json=data))) as client:
        row = call(client, {}, {})
    assert row["rate_limits"] == quota
    assert row["status"] == status
    if status == 429:
        assert row["error"] == "HTTPStatusError"
    else:
        assert row["raw"] == "ok" and row["prompt_tokens"] == 3


def test_missing_quota_not_invented():
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429))) as client:
        assert call(client, {}, {})["rate_limits"] == {}
