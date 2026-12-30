"""Separate verdict, reference completeness and citation precision. Never grade raw prose by keywords."""
from collections import Counter
import json

from .external import LABELS, MODEL, read, require


def compare_sets(chosen, original, alternatives=()):
    """Every approved alternative is a complete set. Preserve the original strict result."""
    selected = set(chosen)
    options = [set(original), *(set(a) for a in alternatives)]
    require(all(bool(option) == bool(options[0]) for option in options), "Cannot waive required evidence")
    # For diagnostic counts favor complete sets, then fewer misses, then fewer extras.
    index = min(range(len(options)), key=lambda i: (len(options[i] - selected), len(selected - options[i])))
    expected = options[index]
    return dict(strict=selected == options[0], exact=selected == expected,
                reference=index, required=len(expected), hit=len(expected & selected),
                missing=sorted(expected - selected), extra=sorted(selected - expected))


def parse(raw):
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate key")
        return dict(pairs)
    try:
        return json.loads(raw, object_pairs_hook=unique)
    except (TypeError, ValueError):
        return None


def score_claim(gold, prediction, available):
    answers = [gold["spans"], *gold.get("alternatives", [])]
    require(gold["relation"] in LABELS and all(set(a) <= available for a in answers), "Invalid key")
    require(bool(gold["spans"]) == (gold["relation"] != "NotMentioned"), "Unsupported gold label")
    valid = (isinstance(prediction, dict) and set(prediction) == {"relation", "spans"}
             and prediction["relation"] in LABELS and isinstance(prediction["spans"], list)
             and all(type(i) is int for i in prediction["spans"]))
    spans = prediction["spans"] if valid else []
    verdict = prediction["relation"] if valid else None
    correct = verdict == gold["relation"]
    ev = compare_sets(spans, gold["spans"], gold.get("alternatives", []))
    invalid_ids = sorted(set(spans) - available)
    has_reference = bool(gold["spans"])
    if not valid:
        risk = "missing_or_invalid"
    elif verdict == "Entailment" and not correct:
        risk = "false_support" if gold["relation"] == "Contradiction" else "unsupported_support"
    elif not correct:
        risk = "wrong_relation"
    elif invalid_ids:
        risk = "invalid_citation"
    elif ev["missing"]:
        risk = "missing_evidence"
    elif ev["extra"]:
        risk = "extra_evidence"
    else:
        risk = "matched"
    return dict(expected=gold["relation"], verdict=verdict, correct=correct, valid=valid,
                strict=correct and ev["strict"], accepted=correct and ev["exact"],
                supported=has_reference and correct and not ev["missing"] and not invalid_ids,
                invalid_ids=invalid_ids, evidence=ev, issue=risk)


def external_report(rows):
    inputs = read("external.json")
    require(len(rows) == len(inputs) == 8, "Incomplete external run")
    ledger = read("../exposure/phase26d.json")["sources"]
    require(len(ledger) == len({m["source"] for m in inputs}) == 8, "Repeated source")
    details = {}
    for row, doc in zip(rows, inputs, strict=True):
        require(ledger["contract-nli-" + str(doc["id"])] == doc["source"], "Exposure mismatch")
        require(row["model"] == MODEL and row["id"] == doc["id"] and
                row["request_hash"] == doc["request_hash"], "Wrong case, request or model")
        expected = doc["claims"]
        require(len(expected) == 4, "Incomplete key")
        valid_ids = set(range(1, len(doc["offsets"])+1)) - set(doc["blank"])
        answer = parse(row.get("raw")) if (row.get("status") == 200 and
                  row.get("done_reason") == "stop" and "error" not in row) else None
        if not isinstance(answer, dict) or not answer.keys() <= expected.keys():
            answer = {}
        for tag, gold in expected.items():
            key = str(doc["id"]) + "/" + gold["hypothesis"]
            require(key not in details, "Duplicate proposition")
            details[key] = score_claim(gold, answer.get(tag), valid_ids)
    all_scores = list(details.values())
    counts = {k: sum(s[k] for s in all_scores) for k in ("correct", "valid", "strict", "accepted", "supported")}
    counts.update(n=len(details), issues=dict(Counter(s["issue"] for s in all_scores)),
                  reference_claims=sum(bool(s["evidence"]["required"]) for s in all_scores),
                  required=sum(s["evidence"]["required"] for s in all_scores),
                  matched=sum(s["evidence"]["hit"] for s in all_scores),
                  extra=sum(len(s["evidence"]["extra"]) for s in all_scores),
                  invalid_ids=sum(len(s["invalid_ids"]) for s in all_scores),
                  confusion={k: dict(Counter(s["verdict"] or "invalid" for s in all_scores
                                             if s["expected"] == k)) for k in LABELS})
    return dict(summary=counts, details=details)
