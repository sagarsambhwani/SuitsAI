"""Reconcile all requests and paired decisions. No API calls, no retries, no relabeling."""
import argparse
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
from statistics import median

from benchmark.phase26b.task import MODELS
from benchmark.phase26d.external import LABELS
from benchmark.phase26d.score import parse, score_claim
from benchmark.phase26groq.run import MODEL
from .inputs import ARMS, HERE, read, require
from .run import verify

ALL = [*MODELS, MODEL]


def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def validate_manifest(docs):
    require(len(docs) == len({d["id"] for d in docs}) == 6, "Document count changed")
    require(len({d["source"] for d in docs}) == 6, "Duplicate document")
    require(read("../exposure/phase26e.json")["sources"] ==
            {"contract-nli-" + str(d["id"]): d["source"] for d in docs}, "Exposure mismatch")
    require(set(map(tuple, (d["order"] for d in docs))) == set(permutations(ARMS)), "Order imbalance")
    for d in docs:
        refs = d["reference"]
        require(set(refs) == {"claim1", "claim2", "claim3"} and
                {v["relation"] for v in refs.values()} == set(LABELS), "Unexpected claim mix")
        cited = {n for v in refs.values() for n in v["spans"]}
        arms = d["arms"]
        require(cited == set(arms["B"]["available"]) == set(arms["C"]["available"]) and
                cited <= set(arms["A"]["available"]), "Evidence drift")
        require(all(set(arm["requests"]) == set(ALL) for arm in arms.values()), "Model missing")


def check_row(row, model, doc, arm):
    meta = doc["arms"][arm]
    require((row["model"], row["id"], row["arm"]) == (model, doc["id"], arm), "Unexpected run order")
    require(row["input"] == meta["input"] and row["request_hash"] == meta["requests"][model],
            "Modified input")
    if model in MODELS:
        require(row["digest"] == MODELS[model], "Model changed")
    if "error" not in row:
        require(row["status"] == 200 and 0 < row["completion_tokens"] <= 384 and
                row["prompt_tokens"] > 0, "Invalid completion counts")
        if model in MODELS:
            require(row["prompt_tokens"] + row["completion_tokens"] < 8192, "Possible context overflow")


def grade(row, doc, arm):
    response = parse(row.get("raw")) if (row.get("status") == 200 and
                  row.get("done_reason") == "stop" and "error" not in row) else None
    if not isinstance(response, dict) or not response.keys() <= doc["reference"].keys():
        response = {}
    available = set(doc["arms"][arm]["available"])
    return {str(doc["id"]) + "/" + ref["hypothesis"]: score_claim(ref, response.get(tag), available)
            for tag, ref in doc["reference"].items()}


def summarize(scored, runs):
    vals = list(scored.values())
    has_evidence = [v for v in vals if v["expected"] != "NotMentioned"]
    counts = {k: sum(v[k] for v in vals) for k in ("correct", "strict", "valid", "supported")}
    return dict(**counts, n=len(vals), evidence_claims=len(has_evidence),
                evidence_correct=sum(v["correct"] for v in has_evidence),
                wrong_with_exact_citations=sum(v["evidence"]["strict"] and not v["correct"]
                                               for v in has_evidence),
                invalid_ids=sum(len(v["invalid_ids"]) for v in vals),
                issues=dict(Counter(v["issue"] for v in vals)),
                confusion={k: dict(Counter(v["verdict"] or "invalid" for v in vals
                                           if v["expected"] == k)) for k in LABELS},
                completions=dict(Counter(r.get("error") or r.get("done_reason") for r in runs)),
                median_seconds=round(median(r["elapsed"] for r in runs), 4))


def transitions(before, after):
    require(before.keys() == after.keys(), "Unpaired claim")
    changes = dict(gained=[], lost=[], both_correct=[], both_wrong=[], invalid=[])
    for key, a in before.items():
        b = after[key]
        require(a["expected"] == b["expected"], "Relabeled claim")
        if not a["valid"] or not b["valid"]:
            name = "invalid"
        elif a["correct"] == b["correct"]:
            name = "both_correct" if a["correct"] else "both_wrong"
        else:
            name = "gained" if b["correct"] else "lost"
        changes[name].append(key)
    return changes


def evaluate_model(rows, model, docs):
    plan = [(d, arm) for d in docs for arm in d["order"]]
    require(len(rows) == len(plan), "Missing or repeated call")
    details = {a: {} for a in ARMS}
    for row, (doc, arm) in zip(rows, plan, strict=True):
        check_row(row, model, doc, arm)
        details[arm].update(grade(row, doc, arm))
    require(all(len(v) == 18 for v in details.values()), "Missing or repeated claim")
    stats = {arm: summarize(details[arm], [r for r in rows if r["arm"] == arm]) for arm in ARMS}
    pairs = {a+b: transitions(details[a], details[b]) for a, b in ("AB", "BC", "AC")}
    return dict(summary=stats, pairs=pairs, details=details)


def audit(rows, dataset=None):
    if dataset:
        verify(dataset)
    docs = read("manifest.json")
    validate_manifest(docs)
    require([r["model"] for r in rows] == [m for m in ALL for _ in range(18)], "Run count/order changed")
    return {m: evaluate_model([r for r in rows if r["model"] == m], m, docs) for m in ALL}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--dataset", type=Path)
    cli.add_argument("--record", type=Path, nargs=2, metavar=("LOCAL", "GROQ"))
    args = cli.parse_args()
    archive = HERE / "responses.jsonl"
    rows = ([v for f in args.record for v in records(f)] if args.record else records(archive))
    report = audit(rows, args.dataset)
    if args.record:
        require(args.dataset, "Original dataset required")
        with archive.open("x", encoding="utf8") as out:
            for row in rows:
                print(json.dumps(row), file=out)
        with (HERE / "results.json").open("x", encoding="utf8") as out:
            print(json.dumps(report, indent=2), file=out)
    require(records(archive) == rows and read("results.json") == report, "Score archive changed")
    for model, result in report.items():
        print(model)
        for arm, s in result["summary"].items():
            print(arm, s["correct"], s["strict"], s["evidence_correct"], s["valid"],
                  s["issues"], s["invalid_ids"])
        print({pair: {k: len(v) for k, v in r.items()} for pair, r in result["pairs"].items()})


if __name__ == "__main__":
    main()
