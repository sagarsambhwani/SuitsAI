"""Single-use, locally served model comparison. Never retry a scored example."""
import argparse
import json
from pathlib import Path
import time
import httpx
import psutil

from .task import HERE, MODELS, digest, payload, read, windows

URL = "http://127.0.0.1:11489/api/"
WARM = ("deliver copies", ["Cover", "Couriers must deliver copies to clients.", "Keep receipts."])


def lock():
    files = ["task.py", "run.py", "cases.json", "sources.json", "PROTOCOL.md"]
    sources = {s["id"]: s["sha256"] for s in read("sources.json") if s["selected"]}
    return dict(id="phase26b", sources=sources,
                files={name: digest((HERE / name).read_bytes().replace(b"\r\n", b"\n")) for name in files})


def call(client, model, key, focus, lines):
    request = payload(model, focus, lines)
    row = dict(model=model, id=key, input=digest(json.dumps(request["messages"]).encode()))
    row["available_before"] = psutil.virtual_memory().available
    start = time.perf_counter()
    try:
        response = client.post("chat", json=request)
        row["elapsed"] = round(time.perf_counter() - start, 4)
        response.raise_for_status()
        reply = response.json()
        assert reply["model"] == model
        row.update({k: reply.get(k) for k in ("done_reason", "load_duration", "eval_count",
                    "eval_duration", "prompt_eval_count", "prompt_eval_duration")})
        row["raw"] = reply["message"]["content"]
        row["thinking_chars"] = len(reply["message"].get("thinking", ""))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        row.update(error=type(exc).__name__, elapsed=round(time.perf_counter() - start, 4))
    row["available_after"] = psutil.virtual_memory().available
    try:
        active = next(v for v in client.get("ps").json()["models"] if v["name"] == model)
        assert active["digest"] == MODELS[model]
        row.update({k: active.get(k) for k in ("size", "size_vram", "context_length")})
    except (StopIteration, httpx.HTTPError, ValueError, KeyError) as exc:
        row["memory_error"] = type(exc).__name__
    return row


def run(root, output):
    assert lock() == read("../exposure/phase26b.json")
    cases = list(windows(root))
    assert len(cases) == 10
    with httpx.Client(base_url=URL, timeout=240, trust_env=False) as client, output.open("x", encoding="utf8") as out:
        available = {m["name"]: m["digest"] for m in client.get("tags").json()["models"]}
        assert all(available.get(m) == h for m, h in MODELS.items())
        version = client.get("version").json()["version"]
        a, b, c = MODELS
        for group, order in enumerate(((a, b, c), (c, b, a))):
            for model in order:
                batch = cases[group*5:group*5+5]
                try:
                    for key, focus, lines in [("warm", *WARM), *batch]:
                        row = call(client, model, key, focus, lines)
                        row.update(group=group, version=version)
                        print(json.dumps(row), file=out, flush=True)
                        print(group, model, key, row.get("done_reason", row.get("error")), row["elapsed"], flush=True)
                finally:
                    client.post("generate", json=dict(model=model, stream=False, keep_alive=0)).raise_for_status()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("pdf_folder", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    run(args.pdf_folder, args.output)
