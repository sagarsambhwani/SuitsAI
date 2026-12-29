"""Verify the run against the Phase 24 commit, pinned external inputs and visual checks."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from services.inspection import MAX_BYTES, capture_source

ROOT = Path(__file__).parent
BASELINE = "71a1087254388bfe96de8cc2765d324e35815971"


def prior(filename):
    return subprocess.check_output(["git", "show", f"{BASELINE}:benchmark/phase24/{filename}"])


def rows(name):
    return [json.loads(s) for s in (ROOT / name).read_bytes().splitlines()]


def check_manifest(manifest, results):
    for src, row in zip(manifest, results, strict=True):
        assert src["sha256"] == row["sha256"] and src["id"] == row["id"]
        assert row["expected"] == src["pages"]
        if "error" not in row:
            assert row["counts"]["pypdf"] == row["counts"]["pymupdf"] == row["pages"] == src["pages"]
            assert row["partial"] == bool(row["failed"] or row["errors"])
            for key in ("no_pypdf", "no_pymupdf", "image_no_text"):
                assert row[key] == sorted(set(row[key]))
                assert all(1 <= n <= row["pages"] for n in row[key])
            assert set(row["image_no_text"]) <= set(row["no_pypdf"]) & set(row["no_pymupdf"])
            assert 0 <= row["without_overlap"] <= row["images"] <= row["pages"]
            assert 0 <= row["tables"] <= row["pages"]


def transfer_checks(directory):
    results = rows("transfer.jsonl")
    labels = json.loads((ROOT / "expected.json").read_bytes())
    assert set(labels) == {r["id"] for r in results}
    checks = []
    for row in results:
        key = row["id"]
        data = (directory / (key + ".pdf")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        if labels[key] == ["over_limit"]:
            assert len(data) > MAX_BYTES and row.get("error") == "Expected a PDF up to 8 MB"
            checks.append(dict(id=key, rejected_bytes=len(data)))
            continue
        report = capture_source(data)
        page = report["pages"][0]
        assert not report["partial"] and report["page_counts"] == row["counts"]
        found = {"text": bool(page["text_boxes"]), "image": bool(page["images"]),
                 "paths": any(k.endswith("-path") for k in page["marks"])}
        checks.append(dict(id=key, observed=found, pypdf=page["pypdf_nonspace"],
                           pymupdf=page["pymupdf_nonspace"],
                           missing=[name for name in labels[key] if not found[name]]))
    return checks


def run():
    known = json.loads(prior("sources.json")) + json.loads(prior("fresh.json"))
    transfer = json.loads((ROOT / "transfer.json").read_bytes())
    assert len({r["sha256"] for r in known + transfer}) == len(known) + len(transfer) == 74
    labels = json.loads((ROOT / "expected.json").read_bytes())
    observations = json.loads((ROOT / "observations.json").read_bytes())
    assert {src["id"] for src in transfer} == set(labels)
    for sample, src, measured in zip(observations, transfer, rows("transfer.jsonl"), strict=True):
        assert sample["id"] == src["id"]
        expected = labels[sample["id"]]
        if expected == ["over_limit"]:
            assert sample["rejected_bytes"] > MAX_BYTES and "error" in measured
        else:
            assert "error" not in measured and not sample["missing"]
            assert all(sample["observed"][feature] for feature in expected)
    current = rows("regression.jsonl")
    check_manifest(known, current)
    check_manifest(transfer, rows("transfer.jsonl"))
    old = [json.loads(line) for name in ("regression.jsonl", "holdout.jsonl")
           for line in prior(name).splitlines()]
    for row, ref in zip(current, [r for r in old if r["reader"] == "pypdf"], strict=True):
        assert row["id"] == ref["id"] and "error" not in row
        assert bool(row["no_pypdf"]) == ("error" in ref)
    for name, results in [("regression", current), ("transfer", rows("transfer.jsonl"))]:
        print(name, "files", len(results), "rejections", sum("error" in r for r in results))
        accepted = [r for r in results if "error" not in r]
        print({k: sum(r[k] for r in accepted) for k in
               ("pages", "images", "without_overlap", "tables", "different_sequence", "partial")})
        print({k: sum(len(r[k]) for r in accepted) for k in
               ("no_pypdf", "no_pymupdf", "image_no_text", "failed")})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Audit requires assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--transfer", type=Path, help="Recheck rendered probes against local sources")
    args = parser.parse_args()
    run()
    if args.transfer:
        checks = transfer_checks(args.transfer)
        print(json.dumps(checks, indent=2))
        assert checks == json.loads((ROOT / "observations.json").read_bytes())
        assert not any(x.get("missing") for x in checks)
