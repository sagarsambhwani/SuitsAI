"""Replay the Phase 26B messages against one hosted model. No retries."""
import argparse
import getpass
import json
import os
from pathlib import Path
import time

import httpx

from benchmark.phase26b.audit import audit, decode
from benchmark.phase26b.run import WARM
from benchmark.phase26b.task import HERE as ORIGINAL, digest, payload, valid, windows

MODEL = "qwen/qwen3.8-27b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


RATE_HEADERS = (
    "retry-after",
    "x-ratelimit-limit-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-remaining-tokens",
)


def request(focus, lines):
    src = payload(MODEL, focus, lines)
    options = src["options"]
    assert src["think"] is False
    return dict(model=MODEL, messages=src["messages"], stream=False,
                max_completion_tokens=options["num_predict"], temperature=options["temperature"],
                seed=options["seed"], reasoning_effort="none",
                response_format=dict(type="json_schema", json_schema=dict(
                    name="evidence_selection", strict=True, schema=src["format"])))


def prompts(root):
    local = [json.loads(line) for line in (ORIGINAL / "responses.jsonl").read_bytes().splitlines()]
    audit(local, root)
    expected = {r["id"]: r["input"] for r in local}
    items = list(windows(root))
    assert len(items) == 10
    batches = []
    for group in (0, 1):
        for name, focus, lines in [("warm", *WARM), *items[5*group:5*group+5]]:
            body = request(focus, lines)
            fingerprint = digest(json.dumps(body["messages"]).encode())
            assert fingerprint == expected[name]
            batches.append((dict(group=group, id=name, input=fingerprint, model=MODEL,
                                 request_hash=digest(json.dumps(body, sort_keys=True).encode())), body))
    return batches


def call(client, meta, body):
    row = dict(meta)
    start = time.perf_counter()
    try:
        resp = client.post(ENDPOINT, json=body)
        row.update(elapsed=round(time.perf_counter() - start, 4), status=resp.status_code)
        row['rate_limits'] = {name: resp.headers[name] for name in RATE_HEADERS if name in resp.headers}
        if resp.status_code == 400:
            try:
                payload = resp.json()
            except ValueError:
                payload = None
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                row["provider_code"] = error.get("code")
                row["provider_type"] = error.get("type")
        resp.raise_for_status()
        data = resp.json()
        if data["model"] != meta.get("model", MODEL):
            raise ValueError("Unexpected model")
        answer = data["choices"][0]
        usage = data["usage"]
        row.update(done_reason=answer["finish_reason"], raw=answer["message"]["content"],
                   prompt_tokens=usage["prompt_tokens"], completion_tokens=usage["completion_tokens"],
                   reasoning_tokens=usage.get("completion_tokens_details", {}).get("reasoning_tokens"),
                   fingerprint=data.get("system_fingerprint"))
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        row.update(error=type(exc).__name__, elapsed=round(time.perf_counter() - start, 4))
    return row


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--send", type=Path, help="New private output file. Omit for offline checks.")
    args = cli.parse_args()
    batches = prompts(args.root)
    print("All 10 messages and both warm-ups match the local archive.", flush=True)
    if args.send is None:
        return
    key = os.environ.get("GROQ_API_KEY") or getpass.getpass("Groq access: ")
    with httpx.Client(headers={"Authorization": "Bearer " + key.strip()},
                      trust_env=False, timeout=80) as client, args.send.open("x", encoding="utf8") as out:
        for idx, (meta, body) in enumerate(batches):
            if idx:
                time.sleep(7)
            result = call(client, meta, body)
            print(json.dumps(result), file=out, flush=True)
            print(idx, meta["id"], result.get("status"), result.get("done_reason"), result["elapsed"], flush=True)
            if result.get("status") in (401, 403) or (idx == 0 and not valid(decode(result))):
                raise RuntimeError("Access or warm-up failed. Review before proceeding.")


if __name__ == "__main__":
    main()
