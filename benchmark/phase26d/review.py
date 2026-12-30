"""Prepare label-free local reviews and adjudicate before matching whole alternatives."""
import argparse
import json
from pathlib import Path

from benchmark.phase26c import audit as old
from benchmark.phase26c.run import documents, ARMS, FIELDS, valid
from .bank import predictions, verify_inputs
from .external import HERE, fingerprint, require
from .score import parse


def packet(root):
    verify_inputs()
    cases = {c["id"]: c for c in old.read("cases.json")}
    sources = {s["id"]: s for s in old.read("sources.json") if s["selected"]}
    items = []
    for key, focus, _, paras in documents(root):
        c = cases[key]
        src = sources[c["source"]]
        items.append(dict(id=key, page=c["page"], focus=focus, paragraphs=paras,
                          url=src["url"], source=src["sha256"]))
    return dict(batch=fingerprint(items), cases=items)


def export(root, path, subset=None):
    data = packet(root)
    if subset is not None:
        require(subset, "No pending cases")
        data["cases"] = [c for c in data["cases"] if c["id"] in subset]
    content = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = (HERE / "review.html").read_text(encoding="utf8").replace("__PACKET__", content)
    with path.open("x", encoding="utf8") as out:
        out.write(page)


def normalize(item, case):
    require(valid(item), "Each alternative needs three arrays of integer IDs")
    require(all(len(s) == len(set(s)) for s in item.values()), "Duplicate selection")
    ev = set(item["evidence"])
    paragraphs = case["paragraphs"]
    require(ev <= set(range(1, len(paragraphs)+1)) and
            any(case["focus"] in paragraphs[i-1] for i in ev), "Missing focus or invalid ID")
    require(all(set(v) <= ev for v in item.values()), "Roles must point to selected evidence")
    return {k: sorted(item[k]) for k in FIELDS}


def validate(data, review, *, partial=False):
    require(isinstance(review, dict) and review.get("batch") == data["batch"], "Wrong batch")
    name = review.get("reviewer")
    require(isinstance(name, str) and name.strip(), "Reviewer identifier required")
    records = review.get("cases")
    cases = {c["id"]: c for c in data["cases"]}
    require(isinstance(records, dict) and records.keys() <= cases.keys(), "Unexpected case")
    if not partial:
        require(records.keys() == cases.keys(), "Missing case")
    result = {}
    for key, row in records.items():
        require(isinstance(row, dict) and isinstance(row.get("alternatives"), list), "Missing alternatives")
        choices = [normalize(a, cases[key]) for a in row["alternatives"]]
        require(isinstance(row.get("reason"), str) and row["reason"].strip(), "Rationale required")
        require(len({fingerprint(c) for c in choices}) == len(choices), "Duplicate alternative")
        result[key] = sorted(choices, key=fingerprint)
    return name.strip().casefold(), result


def reconcile(data, left, right, adjudication=None):
    one, a = validate(data, left)
    two, b = validate(data, right)
    require(one != two, "Reviewers must be distinct")
    agreed = {k: v for k, v in a.items() if v and v == b[k]}
    disputed = sorted(a.keys() - agreed.keys())
    resolved = {}
    if adjudication is not None:
        third, choices = validate(data, adjudication, partial=True)
        require(third not in (one, two), "Separate adjudicator required")
        require(choices.keys() <= set(disputed), "Cannot override agreement")
        resolved = {k: v for k, v in choices.items() if v}
    return dict(agreed=sorted(agreed), adjudicated=sorted(resolved),
                pending=sorted(set(disputed) - resolved.keys()), references={**agreed, **resolved})


def assess(refs):
    cases = {c["id"]: c for c in old.read("cases.json")}
    answers = predictions()
    out = {}
    for arm in ARMS:
        by_case = {}
        for key, options in refs.items():
            hits = [i for i, reference in enumerate(options)
                    if old.score(cases[key], arm, answers[arm][key], reference)["exact"]]
            by_case[key] = dict(matched_options=hits, accepted=bool(hits))
        out[arm] = dict(reviewed=len(refs), accepted=sum(v["accepted"] for v in by_case.values()),
                        total=len(cases), details=by_case)
    return out


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("pdfs", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export", type=Path)
    mode.add_argument("--reviews", type=Path, nargs=2)
    cli.add_argument("--adjudication", type=Path)
    cli.add_argument("--export-pending", type=Path)
    args = cli.parse_args()
    if args.export:
        export(args.pdfs, args.export)
    else:
        a, b = [parse(p.read_bytes()) for p in args.reviews]
        extra = parse(args.adjudication.read_bytes()) if args.adjudication else None
        require(not args.adjudication or isinstance(extra, dict), "Invalid adjudication")
        decision = reconcile(packet(args.pdfs), a, b, extra)
        if args.export_pending:
            export(args.pdfs, args.export_pending, decision["pending"])
        print(json.dumps(dict(decision=decision, outcomes=assess(decision["references"]),
                              review_hashes=[fingerprint(r) for r in (a, b, extra) if r]), indent=2))
