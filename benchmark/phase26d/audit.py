"""Recalculate all results without an API key. Provide the source files to verify provenance."""
import argparse
import json
from pathlib import Path

from benchmark.phase26c.audit import load_rows
from .bank import bank_selection, decisions
from .external import HERE, prepare, read, require
from .score import external_report


def audit(rows, bank_root=None, dataset=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for earlier audits")
    if dataset:
        require([m for m, _ in prepare(dataset)] == read("external.json"), "Changed external references")
    return dict(selection=bank_selection(bank_root), decisions=decisions(),
                external=external_report(rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--pdfs", type=Path)
    cli.add_argument("--dataset", type=Path)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    archive = HERE / "responses.jsonl"
    rows = load_rows(args.record or archive)
    result = audit(rows, args.pdfs, args.dataset)
    if args.record:
        require(args.pdfs and args.dataset, "Record only after verifying all sources")
        with archive.open("x", encoding="utf8") as out:
            for row in rows:
                print(json.dumps(row), file=out)
        with (HERE / "results.json").open("x", encoding="utf8") as out:
            print(json.dumps(result, indent=2), file=out)
    require(load_rows(archive) == rows and read("results.json") == result, "Archive mismatch")
    print(result["external"]["summary"])
    for arm, scores in result["selection"].items():
        print(arm, scores["counts"])
    for name, arms in result["decisions"].items():
        print(name, {a: s["counts"] for a, s in arms.items()})
