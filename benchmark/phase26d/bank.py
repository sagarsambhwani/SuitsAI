"""Historical controls. A bounds match is never interpreted as operational compliance."""
from collections import Counter

from benchmark.phase26b.task import digest
from benchmark.phase26c import audit as old
from benchmark.phase26c.run import ARMS, answer
from .external import HERE, read, require


def inputs():
    names = ("phase26c/responses.jsonl", "phase26c/cases.json", "phase26c/results.json",
             "us-results.jsonl", "lfm-challenge.jsonl")
    return {name: digest((HERE.parent / name).read_bytes().replace(b"\r\n", b"\n")) for name in names}


def verify_inputs():
    require(inputs() == read("archive.json"), "Historical inputs have changed")


def bank_selection(root=None):
    verify_inputs()
    rows = old.load_rows(old.HERE / "responses.jsonl")
    report = old.audit(rows, root)
    require(report == old.read("results.json"), "Strict 26C results changed")
    out = {}
    for arm in ARMS:
        counts = Counter()
        details = {}
        for key, sample in report["details"][arm].items():
            roles = sample["roles"]
            flags = []
            for field, score in roles.items():
                for reason in ("invalid", "invented", "missing", "extra"):
                    if score[reason]:
                        flags.append(field + "_" + reason)
            counts.update(flags)
            complete = not sample["missing_lines"] and not roles["evidence"]["invalid"]
            text = ("exact" if sample["full_text_exact"] else
                    "extra_only" if complete else "incomplete")
            counts["text_" + text] += 1
            counts["strict"] += int(sample["exact"])
            counts["strict_with_full_text"] += int(sample["exact"] and sample["full_text_exact"])
            counts["role_exact_with_complete_text"] += int(
                complete and all(roles[k]["exact"] for k in ("conditions", "exceptions")))
            details[key] = dict(strict=sample["exact"], text=text, flags=flags)
        out[arm] = dict(n=len(details), counts=dict(counts), details=details,
                        semantic_correctness=None, false_clearance=None)
    return out


def decision_report(rows, field):
    counts = Counter()
    issues = {}
    for row in rows:
        key = row["case"]
        target = row["expected"]
        workflow = row["workflow"]
        status = workflow["status"] if isinstance(workflow, dict) else workflow
        value = ({"bounds_consistent": "consistent", "possible_gap": "conflict",
                  "insufficient": "unknown"}.get(status) if field == "workflow" else
                 row["opinion"]["relation"] if "opinion" in row else row.get("raw"))
        require(target in {"consistent", "conflict", "unknown"} and key not in issues,
                "Unknown reference or repeated case")
        if value not in {"consistent", "conflict", "unknown"}:
            category = "invalid"
        elif value == target:
            category = "correct"
        elif value == "consistent":
            category = "false_match" if target == "conflict" else "unsupported_match"
        elif value == "unknown":
            category = "deferred"
        else:
            category = "false_alarm" if target == "consistent" else "unsupported_conflict"
        counts[category] += 1
        issues[key] = dict(expected=target, answer=value, outcome=category)
    return dict(n=len(rows), counts=dict(counts), details=issues,
                conflicts=sum(r["expected"] == "conflict" for r in rows),
                detected=sum(v["expected"] == "conflict" and v["answer"] == "conflict"
                             for v in issues.values()), citation_score=None)


def decisions():
    verify_inputs()
    us = old.load_rows(HERE.parent / "us-results.jsonl")
    sets = {"ATM": old.load_rows(HERE.parent / "lfm-challenge.jsonl")}
    sets.update({"US_" + v: [r for r in us if r["version"] == v] for v in ("prior", "trial")})
    require([len(v) for v in sets.values()] == [8, 10, 10], "Incomplete archive")
    return {k: {field: decision_report(rows, field) for field in ("model", "workflow")}
            for k, rows in sets.items()}


def predictions():
    """Recreate original sets, preserving errors, for a separate reviewed comparison."""
    verify_inputs()
    rows = old.load_rows(old.HERE / "responses.jsonl")
    cases = old.read("cases.json")
    old.validate(rows, {case["id"]: case for case in cases}, None)
    grouped = {arm: {} for arm in ARMS}
    for row in rows:
        if row["arm"] in grouped:
            grouped[row["arm"]].setdefault(row["id"], {}).update(answer(row))
    return grouped
