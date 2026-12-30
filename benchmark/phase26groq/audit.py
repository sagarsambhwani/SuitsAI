"""Recount the paired run offline, optionally checking each PDF and request hash."""
import argparse
import json
from pathlib import Path

from benchmark.phase26b.audit import audit as local_audit, decode, distribution, summary
from benchmark.phase26b.task import HERE as ORIGINAL, FIELDS, compare, read
from .run import MODEL, prompts

HERE = Path(__file__).parent


def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def audit(rows, root=None):
    local = records(ORIGINAL / "responses.jsonl")
    baseline = local_audit(local)
    assert baseline == read("results.json")
    cases = {c["id"]: c for c in read("cases.json")}
    expected = [(r["group"], r["id"], r["input"]) for r in local if r["model"] == local[0]["model"]]
    assert len(expected) == 12
    assert [(r["group"], r["id"], r["input"]) for r in rows] == expected
    assert all(r["model"] == MODEL for r in rows)
    if root:
        for (meta, _), row in zip(prompts(root), rows, strict=True):
            assert all(row[k] == v for k, v in meta.items())
    scored = [r for r in rows if r["id"] != "warm"]
    assert len(scored) == len(cases)
    details = {}
    for row in scored:
        if "error" not in row:
            assert row["status"] == 200 and row["completion_tokens"] <= 384
        key = row["id"]
        details[key] = compare(cases[key], decode(row))
    metrics = summary(list(details.values()))
    metrics["positive_cases"] = {}
    for k in FIELDS[1:]:
        keys = [key for key, case in cases.items() if case["gold"][k]]
        metrics["positive_cases"][k] = dict(total=len(keys), exact=sum(details[key][k]["exact"] for key in keys))
    normal = [r for r in scored if r.get("done_reason") == "stop" and "error" not in r]
    metrics["runtime"] = dict(completed=len(normal),
                              seconds_min_median_max=distribution(r["elapsed"] for r in normal),
                              warmup_seconds=[r["elapsed"] for r in rows if r["id"] == "warm"],
                              input_tokens=sum(r["prompt_tokens"] for r in normal),
                              output_tokens=sum(r["completion_tokens"] for r in normal))
    return dict(model=MODEL, summary=metrics, details=details)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("--pdf-folder", type=Path)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    archive = HERE / "responses.jsonl"
    result = HERE / "results.json"
    rows = records(args.record or archive)
    report = audit(rows, args.pdf_folder)
    if args.record:
        with archive.open("x", encoding="utf8") as out:
            for row in rows:
                print(json.dumps(row), file=out)
        with result.open("x", encoding="utf8") as out:
            print(json.dumps(report, indent=2), file=out)
    assert rows == records(archive) and report == json.loads(result.read_bytes())
    print(report["summary"])
    for key, detail in report["details"].items():
        print(key, "full" if detail["complete"] else "partial",
              {k: (detail[k]["missing"], detail[k]["extra"]) for k in FIELDS if not detail[k]["exact"]})
