"""Offline replay. Use identical reference units and record all disagreements."""
import argparse
import json
from pathlib import Path
from statistics import median

from benchmark.phase26b.task import FIELDS
from .run import ARMS, HERE, MODEL, REVIEWER, answer, documents, plan, read, requests

ALL = (*ARMS, "focus", "window")


def load_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def mapping(case):
    """One entry per physical line. IDs are one-based within each window."""
    ends = case["ends"]
    return {line - case["first"] + 1: i
            for i, (prev, end) in enumerate(zip([case["first"]-1] + ends[:-1], ends), 1)
            for line in range(prev+1, end+1)}


def expand(case, selected):
    return {line for line, para in mapping(case).items() if para in selected}


def measure(expected, selected, limit):
    expected = set(expected)
    actual = set(selected or [])
    return dict(exact=selected is not None and actual == expected, invalid=selected is None,
                hit=len(actual & expected), required=len(expected),
                missing=sorted(expected-actual), extra=sorted(actual-expected),
                invented=sorted(v for v in actual if not 1 <= v <= limit))


def score(case, arm, prediction, reference):
    line_map = mapping(case)
    n = len(case["ends"])
    roles = {}
    for k in FIELDS:
        values = prediction.get(k)
        if arm == "lines" and values is not None:
            values = [line_map.get(i, i) for i in values]
        roles[k] = measure(reference[k], values, n)
    evidence = prediction.get("evidence")
    if arm != "lines" and evidence is not None:
        outside = [v for v in set(evidence) if v < 1 or v > n]
        evidence = expand(case, evidence) | {len(line_map)+i+1 for i in range(len(outside))}
    raw = measure(expand(case, reference["evidence"]), evidence, len(line_map))
    return dict(roles=roles, exact=all(v["exact"] for v in roles.values()),
                full_text_exact=raw["exact"], missing_lines=len(raw["missing"]),
                extra_lines=len(raw["extra"]))


def summarize(scores):
    result = dict(n=len(scores), exact=sum(s["exact"] for s in scores),
                  full_text_exact=sum(s["full_text_exact"] for s in scores))
    for k in FIELDS:
        parts = [s["roles"][k] for s in scores]
        counts = {key: sum(v[key] for v in parts) for key in ("exact", "invalid", "hit", "required")}
        counts.update({key: sum(len(v[key]) for v in parts) for key in ("missing", "extra", "invented")})
        counts.update(positive=sum(v["required"] > 0 for v in parts),
                      positive_exact=sum(v["required"] > 0 and v["exact"] for v in parts))
        result[k] = counts
    return result


def validate(rows, cases, root):
    manifest = read("requests.json")
    order = [(m["id"], m["arm"], m["field"]) for m in manifest]
    assert order == list(plan([(key,) for key in cases]))
    assert len(manifest) == len(rows) == len(set(order)) == 48
    for row, meta in zip(rows, manifest, strict=True):
        assert all(row[k] == v for k, v in meta.items())
        assert row["model"] == (REVIEWER if row["arm"] == "review" else MODEL)
        assert row["elapsed"] >= 0
        if "error" not in row:
            assert row["status"] == 200
            assert row["completion_tokens"] <= (1536 if row["arm"] == "review" else 384)
    anchors = read("anchors.json")
    assert set(anchors) == set(cases)
    if root:
        assert [m for m, body in requests(root)] == manifest
        assert anchors == {key: next(i for i, p in enumerate(parts, 1) if focus in p)
                           for key, focus, _, parts in documents(root)}
    return anchors


def audit(rows, root=None):
    cases = {c["id"]: c for c in read("cases.json")}
    anchors = validate(rows, cases, root)
    gold = {k: c["gold"] for k, c in cases.items()}
    second, predictions, problems, disagreements = {}, {}, {}, {}
    durations = {arm: [] for arm in ARMS}
    for key, c in cases.items():
        current = [r for r in rows if r["id"] == key]
        reviewed = answer(current[0])
        n = len(c["ends"])
        if not reviewed or any(not 1 <= i <= n for values in reviewed.values() for i in values):
            problems[key] = current[0].get("error", "invalid")
        else:
            second[key] = reviewed
            changes = [f for f in FIELDS if set(gold[key][f]) != set(reviewed[f])]
            if changes:
                disagreements[key] = changes
        predictions[key] = {}
        for arm in ARMS:
            group = [r for r in current if r["arm"] == arm]
            durations[arm].append(round(sum(r["elapsed"] for r in group), 4))
            predictions[key][arm] = {k: v for r in group for k, v in answer(r).items()}
        for arm, ids in (("focus", [anchors[key]]), ("window", list(range(1, n+1)))):
            predictions[key][arm] = dict(evidence=ids, conditions=[], exceptions=[])

    def assess(reference):
        return {arm: {k: score(cases[k], arm, predictions[k][arm], v) for k, v in reference.items()}
                for arm in ALL}

    def totals(details):
        return {arm: summarize(list(scored.values())) for arm, scored in details.items()}

    primary = assess(gold)
    # Secondary diagnostic only. Keep the full predeclared cohort as the primary result.
    overlap = read("overlap.json")["matches"]
    assert set(overlap) == set(gold)
    unique = {k: gold[k] for k in gold if not overlap[k]["full_window"]}
    paired = {k: gold[k] for k in second}
    unanimous = {k: paired[k] for k in paired if k not in disagreements}
    timing = {a: dict(seconds_per_case=t, median=round(median(t), 4), total=round(sum(t), 4))
              for a, t in durations.items()}
    return dict(primary=totals(primary), details=primary, timing=timing,
                no_prior_window_match=totals(assess(unique)),
                review=dict(unavailable=problems, differences=disagreements, agreed=list(unanimous),
                            primary_on_reviewed=totals(assess(paired)),
                            second_on_reviewed=totals(assess(second)),
                            unanimous=totals(assess(unanimous))))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("--record", type=Path)
    cli.add_argument("--pdfs", type=Path)
    opts = cli.parse_args()
    archive = HERE / "responses.jsonl"
    rows = load_rows(opts.record or archive)
    result = audit(rows, opts.pdfs)
    if opts.record:
        with archive.open("x", encoding="utf8") as out:
            for row in rows:
                print(json.dumps(row), file=out)
        with (HERE / "results.json").open("x", encoding="utf8") as out:
            print(json.dumps(result, indent=2), file=out)
    assert result == read("results.json") and rows == load_rows(archive)
    for arm, stats in result["primary"].items():
        print(arm, stats)
    for field, value in result["review"].items():
        print(field, {a: v["exact"] for a, v in value.items()} if field.endswith(("reviewed", "unanimous")) else value)
    print(result["timing"])
