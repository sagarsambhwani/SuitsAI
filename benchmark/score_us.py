"""Score a complete paired run. Keep invalid or missing answers in the denominator."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

from benchmark.us_pairs import cases


def score(rows, labels):
    expected = {(name, version): label for name, label in labels.items()
                for version in ("prior", "trial")}
    if len(rows) != len(expected) or {
        (r["case"], r["version"]): r["expected"] for r in rows
    } != expected:
        raise ValueError("Missing, duplicated or relabelled case")
    output = {}
    mapping = {"consistent": "bounds_consistent", "conflict": "possible_gap",
               "unknown": "insufficient"}
    for version in ("prior", "trial"):
        group = [r for r in rows if r["version"] == version]
        result = {"n": len(group), "median_seconds": median(r["seconds"] for r in group),
                  "errors": sum("error" in r for r in group),
                  "no_terminal": sum(r.get("terminal") is False for r in group)}
        for key in ("raw", "accepted_label", "workflow"):
            def count(a, b):
                return sum(r["expected"] == a and r.get(key) == (
                    mapping[b] if key == "workflow" else b) for r in group)
            result[key] = {
                "exact": sum(count(a, a) for a in mapping),
                "detected_conflicts": count("conflict", "conflict"),
                "false_matches": count("conflict", "consistent"),
                "unsupported_matches": count("unknown", "consistent"),
                "counts": dict(Counter(r.get(key, "error") for r in group)),
            }
        output[version] = result
    return output


if __name__ == "__main__":
    data = Path(__file__).with_name("us-results.jsonl").read_text().splitlines()
    print(json.dumps(score([json.loads(line) for line in data],
                           {name: label for name, _, _, label in cases()}), indent=2))
