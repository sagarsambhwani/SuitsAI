"""Reconcile every recorded check against the two frozen manifests."""
import argparse
from collections import Counter
import json
from pathlib import Path

from benchmark.phase25e.audit import raw_check
from .run import HERE, OLD, READERS, fresh_sources, read, selected

RESULTS = HERE / "results.json"


def reconcile(rows, trial=None):
    sources = fresh_sources() + selected()
    assert [s["id"] for s in sources] == [r["id"] for r in rows]
    archive = {r["id"]: r for r in read(OLD / "results.json")}
    totals = {"fresh": Counter(), "regression": Counter()}
    for item, row in zip(sources, rows, strict=True):
        key = item["id"]
        old = key in archive
        assert row["cohort"] == ("regression" if old else "fresh")
        tally = totals[row["cohort"]]
        labels = read((OLD if old else HERE) / "labels.json")[key]
        assert set(row["counts"].values()) == {item["pages"]}
        assert row["inspected"] == len(row["statuses"]) == item["pages"]
        assert all(set(p) == set(READERS) for p in row["statuses"])
        tally.update(documents=1, pages=item["pages"], errors=len(row["errors"]),
                     disagreements=len(row["disagreements"]), partial=int(any(row["partial"])),
                     reader_failures=sum(v != "ok" for p in row["statuses"] for v in p.values()))
        page, local = row["page"], row["local"]
        if old:
            assert row["baseline_matches_archive"]
            assert all(page[k] == archive[key][k] for k in ("probes", "pairs"))
        assert page["pairs"] == local["pairs"]
        assert len(page["pairs"]) == len(labels.get("pairs", []))
        tally.update(pairs=len(page["pairs"]))
        if trial and not old:
            folder = trial / key
            graph = read(folder / "index.json")
            snapshot = dict(versions=row["versions"], errors={}, inspected=row["inspected"],
                            partial=row["partial"][0], partial_extraction=row["partial"][1],
                            inventory_disagreements=len(row["disagreements"]),
                            fragments=len(graph["fragments"]), tables=len(graph["tables"]),
                            review=dict(Counter(r["reason"] for r in graph["review"])),
                            pages=[dict(number=i, status=s) for i, s in enumerate(row["statuses"], 1)])
            raw_check(trial, item, labels, dict(snapshot, **local))
        for expected, a, b in zip(labels["probes"], page["probes"], local["probes"], strict=True):
            assert [a["page"], a["label"]] == [b["page"], b["label"]] == expected[:2]
            assert a["readers"] == b["readers"]
            tally.update(probes=1)
            tally["page_" + a["stage"]] += 1
            tally["local_" + b["stage"]] += 1
            if "blockers" not in a:
                assert a == b
                continue
            assert a["mutation_rejected"] and b["mutation_rejected"]
            trace = b["scope"]
            assert sorted(a["blockers"]) == trace["page_blockers"]
            removed = set(a["blockers"]) - set(b["blockers"])
            assert removed <= {w["reason"] for w in trace["advisory"]}
            supported = set(trace["support"]) == {"pymupdf", "docling"}
            tally.update(replayed=1, supported=int(supported), mutations_rejected=1)
            for result in (a, b):
                if result["blockers"]:
                    assert result["stage"] == "hold"
                else:
                    assert result["stage"] in {"delivered", "target"}
            if b["stage"] == "delivered":
                assert supported and b["readers"]["pypdf"] == "unique"
    return {k: dict(v) for k, v in totals.items()}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("--trial", type=Path)
    args = cli.parse_args()
    data = ([read(args.trial / s["id"] / "outcome.json") for s in fresh_sources() + selected()]
            if args.trial else read(RESULTS))
    print(json.dumps(reconcile(data, args.trial), indent=2))
    if RESULTS.exists():
        assert data == read(RESULTS)
    else:
        with RESULTS.open("x", encoding="utf8") as f:
            print(json.dumps(data, indent=2), file=f)
