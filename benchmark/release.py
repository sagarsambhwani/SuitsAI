"""Read-only release gates. This command never changes Git branches."""
import json
from pathlib import Path
import subprocess
import sys

from benchmark.freeze import manifest
from benchmark.holdout import report


def measure(rows):
    pairs = {(n, b) for n in ["rbi-atm", "rbi-liability"] for b in ["indusind", "union"]}
    failed = []
    if len(rows) != len(pairs) or {(r["source"], r["bank"]) for r in rows} != pairs:
        failed.append("incomplete pairs")
    for row in rows:
        key = row["source"] + "/" + row["bank"]
        if row.get("status") not in ("possible_gap", "bounds_consistent"):
            failed.append(key + " unresolved")
        if not row.get("terms_in_first"):
            failed.append(key + " requires source inspection")
    return failed


if __name__ == "__main__":
    manifest()
    failures = []
    checks = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests", "checks", "--tb=short"])
    if checks.returncode:
        failures.append("test suite")
    if report()["errors"]:
        failures.append("numeric challenge")
    pairs = subprocess.run([sys.executable, "-m", "benchmark.pairs"], stdout=subprocess.PIPE, text=True)
    if pairs.returncode:
        failures.append("provider run")
    else:
        failures.extend(measure([json.loads(line) for line in pairs.stdout.splitlines()]))
    print(json.dumps({"blockers": failures, "manual_evidence_review_required": True}, indent=2))
    raise SystemExit(int(bool(failures)))
