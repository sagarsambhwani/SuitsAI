"""Reconcile the frozen task, every response, and simple selection baselines."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from .run import WARM, lock
from .task import HERE, MODELS, FIELDS, compare, digest, payload, read, windows


def decode(row):
    if row.get("done_reason") != "stop" or "error" in row:
        return None
    try:
        return json.loads(row["raw"])
    except (ValueError, TypeError, KeyError):
        return None


def distribution(values):
    seq = list(values)
    if not seq:
        return None
    return [round(v, 4) for v in (min(seq), median(seq), max(seq))]


def summary(scores):
    info = dict(cases=len(scores), invalid=sum(v["invalid"] for v in scores),
                complete=sum(v["complete"] for v in scores))
    for k in FIELDS:
        parts = [s[k] for s in scores]
        info[k] = dict(required=sum(p["required"] for p in parts),
                       hit=sum(p["hit"] for p in parts),
                       extra=sum(len(p["extra"]) for p in parts),
                       invented=sum(len(p["invented"]) for p in parts),
                       exact=sum(p["exact"] for p in parts),
                       false_positive_cases=sum(bool(p["extra"]) for p in parts),
                       missed_cases=sum(bool(p["missing"]) for p in parts))
    return info


def profile(rows, warm):
    good = [r for r in rows if "error" not in r and r.get("done_reason") == "stop"]
    return dict(seconds_min_median_max=distribution(r["elapsed"] for r in good),
                warmup_seconds=[r["elapsed"] for r in warm],
                completion_counts=dict(Counter(r.get("done_reason", r.get("error")) for r in rows)),
                allocation_mib=distribution(r["size"]/2**20 for r in rows if "size" in r),
                gpu_mib=distribution(r["size_vram"]/2**20 for r in rows if "size_vram" in r),
                input_tokens=distribution(r["prompt_eval_count"] for r in good),
                output_tokens=distribution(r["eval_count"] for r in good),
                prefill_s=distribution(r["prompt_eval_duration"]/1e9 for r in good),
                decode_s=distribution(r["eval_duration"]/1e9 for r in good))


def audit(rows, root=None):
    assert lock() == read("../exposure/phase26b.json")
    cases = {c["id"]: c for c in read("cases.json")}
    anchors = read("anchors.json")
    assert len(cases) == 10 and set(cases) == set(anchors)
    sources = [s for s in read("sources.json") if s["selected"]]
    assert len(sources) == len({s["sha256"] for s in sources}) == 9
    assert set(c["source"] for c in cases.values()) == {s["id"] for s in sources}
    expected = []
    for group, order in enumerate((list(MODELS), list(reversed(MODELS)))):
        for m in order:
            for key in ["warm", *list(cases)[5*group:5*group+5]]:
                expected.append((group, m, key))
    assert [(r["group"], r["model"], r["id"]) for r in rows] == expected
    assert len({r["version"] for r in rows}) == 1
    for key in ["warm", *cases]:
        assert len({r["input"] for r in rows if r["id"] == key}) == 1
    if root:
        for key, focus, lines in [("warm", *WARM), *windows(root)]:
            if key != "warm":
                assert focus in lines[anchors[key]-1]
            messages = payload(next(iter(MODELS)), focus, lines)["messages"]
            assert all(r["input"] == digest(json.dumps(messages).encode()) for r in rows if r["id"] == key)
    for row in rows:
        if "size" in row:
            assert row["size"] >= row["size_vram"] >= 0 and row["context_length"] == 8192
        if row.get("done_reason") == "stop":
            assert 0 < row["eval_count"] <= 384 and row["prompt_eval_count"] + row["eval_count"] < 8192
    answers = {m: {r["id"]: decode(r) for r in rows if r["model"] == m and r["id"] != "warm"}
               for m in MODELS}
    for mode in ("focus", "window"):
        answers[mode] = {}
        for key, case in cases.items():
            n = case["last"] - case["first"] + 1
            target = set(case["gold"]["evidence"])
            assert anchors[key] in target and target <= set(range(1, n+1))
            assert all(set(case["gold"][k]) <= target for k in FIELDS)
            lines = [anchors[key]] if mode == "focus" else list(range(1, n+1))
            answers[mode][key] = dict(evidence=lines, conditions=[], exceptions=[])
    totals, details = {}, {}
    for name, preds in answers.items():
        details[name] = {key: compare(case, preds[key]) for key, case in cases.items()}
        totals[name] = summary(list(details[name].values()))
        if name in MODELS:
            scoped = [r for r in rows if r["model"] == name]
            totals[name]["runtime"] = profile([r for r in scoped if r["id"] != "warm"],
                                               [r for r in scoped if r["id"] == "warm"])
    return dict(summary=totals, details=details)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("--pdf-folder", type=Path)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    path = HERE / "responses.jsonl"
    raw = (args.record or path).read_bytes()
    results = audit([json.loads(line) for line in raw.splitlines()], args.pdf_folder)
    if args.record:
        with path.open("xb") as f:
            f.write(raw.replace(b"\r\n", b"\n"))
        with (HERE / "results.json").open("x", encoding="utf8") as f:
            print(json.dumps(results, indent=2), file=f)
    assert results == read("results.json")
    for model, totals in results["summary"].items():
        print(model, totals)
