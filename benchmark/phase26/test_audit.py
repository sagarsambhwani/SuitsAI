"""Protect the experiment against missing observations and inflated handoffs."""
import pytest

from benchmark.phase26.audit import RESULTS, read, reconcile


def test_reconcile_denominators():
    counts = reconcile(read(RESULTS))
    for cohort, n in [("fresh", 8), ("regression", 18)]:
        tally = counts[cohort]
        assert tally["probes"] == n
        assert tally["replayed"] == tally["mutations_rejected"]
        assert sum(v for k, v in tally.items() if k.startswith("local_")) == n


def test_dropped_probe_detected():
    rows = read(RESULTS)
    rows[0]["local"]["probes"].pop()
    with pytest.raises((ValueError, AssertionError)):
        reconcile(rows)


def test_invented_handoff_detected():
    rows = read(RESULTS)
    held = next(p for row in rows for p in row["local"]["probes"] if p["stage"] == "hold")
    held["stage"] = "delivered"
    with pytest.raises(AssertionError):
        reconcile(rows)


def test_mutation_failure_detected():
    rows = read(RESULTS)
    quote = next(p for row in rows for p in row["local"]["probes"] if "mutation_rejected" in p)
    quote["mutation_rejected"] = False
    with pytest.raises(AssertionError):
        reconcile(rows)
