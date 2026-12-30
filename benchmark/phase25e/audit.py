"""Reconcile the fixed trial with all expected inputs and independently recount probes."""
import argparse
from collections import Counter
from pathlib import Path
import json

from services.extraction.inventory import check_inventory
from services.structure import reconstruct
from .run import HERE, READERS, read, selected


def raw_check(folder, item, labels, summary):
    """Recheck snapshots. Repeating model replay requires running the full experiment."""
    root = folder / item["id"]
    if "inspection" not in summary["errors"]:
        inventory = read(root / "inventory.json")
        assert inventory["sha256"] == item["sha256"]
        assert len(inventory["pages"]) == summary["inspected"]
        assert summary["partial"] == inventory["partial"]
    if "extraction" in summary["errors"]:
        assert not summary["pages"] and not summary["replay"]
        return
    report = read(root / "readers.json")
    assert report["sha256"] == item["sha256"] and report["versions"] == summary["versions"]
    assert report["partial"] == summary["partial_extraction"]
    pages = {p["page"]: p["outputs"] for p in report["pages"]}
    assert len(pages) == len(report["pages"])
    assert summary["pages"] == [dict(number=n, status={k: r["status"] for k, r in outs.items()})
                                for n, outs in pages.items()]
    if "inventory_disagreements" in summary:
        info = check_inventory(inventory, report)
        assert sum(any(v != 0 for v in q["nonspace_delta"].values())
                   for q in info) == summary["inventory_disagreements"]
    if "structure" not in summary["errors"]:
        graph = read(root / "index.json")
        assert graph == reconstruct(report)
        assert len(graph["fragments"]) == summary["fragments"]
        assert len(graph["tables"]) == summary["tables"]
        assert dict(Counter(q["reason"] for q in graph["review"])) == summary["review"]
        for (n, _, a, b), pair in zip(labels.get("pairs", []), summary["pairs"], strict=True):
            cells = {key: "".join(node["text"].split()) for key, node in graph["fragments"].items()
                     if node["page"] == n and node["reader"] == "docling" and node["span"]["kind"] == "cell"}
            options = [[k for k, t in cells.items() if t == "".join(term.split())] for term in (a, b)]
            assert [len(c) for c in options] == pair["counts"]
            if pair["stage"] == "reproduced":
                x, y = (v[0] for v in options)
                assert any((x, y) in zip(row["cells"], row["cells"][1:]) for t in graph["tables"]
                           if not t["conflict"] for row in t["rows"])
    for (n, _, term), entry in zip(labels["probes"], summary["probes"], strict=True):
        for name, out in pages.get(n, {}).items():
            status = out["status"]
            if status == "ok":
                text = out["text"]
                if term in text:
                    status = "unique" if text.index(term) == text.rindex(term) else "multiple"
                elif "".join(term.split()) in "".join(text.split()):
                    status = "spacing"
                else:
                    status = "absent"
            assert entry["readers"][name] == status


def check_entry(row, labels):
    assert len(row["probes"]) == len(labels["probes"]) == 3
    for probe, (n, label, target) in zip(row["probes"], labels["probes"], strict=True):
        assert probe["page"] == n and probe["label"] == label and target.strip()
        if not probe["readers"]:
            assert probe["stage"] == "missing_page"
            continue
        assert set(probe["readers"]) == set(READERS)
        assert set(probe["readers"].values()) <= {"unique", "multiple", "spacing", "absent", "blank", "failed"}
        stage = probe["stage"]
        if probe["readers"]["pypdf"] != "unique":
            assert stage == "canonical_" + probe["readers"]["pypdf"]
        elif "structure" in row["errors"]:
            assert stage == "structure"
        elif not row["replay"]:
            assert stage == "replay"
        else:
            assert stage in {"quote", "hold", "target", "delivered"}
        if stage in {"hold", "target", "delivered"}:
            assert type(probe["mutation_rejected"]) is bool
            assert bool(probe["blockers"]) == (stage == "hold")
            assert stage != "delivered" or row["ingested"]
        else:
            assert "mutation_rejected" not in probe
    for pair, (n, label, *_) in zip(row["pairs"], labels.get("pairs", []), strict=True):
        assert pair["page"] == n and pair["label"] == label
        assert pair["stage"] in {"structure", "cell_identity", "relationship", "replay", "reproduced"}
        if pair["stage"] == "reproduced":
            assert row["replay"] and pair["counts"] == [1, 1]


def summarize(rows, sources, labels):
    assert [r["id"] for r in rows] == [r["id"] for r in sources]
    assert len(rows) == len(labels) == 6 and set(labels) == {c["id"] for c in rows}
    for item, row in zip(sources, rows, strict=True):
        key = row["id"]
        check_entry(row, labels[key])
        if not row["errors"]:
            assert row["inspected"] == item["pages"] and row["replay"] and row["ingested"]
            assert [p["number"] for p in row["pages"]] == list(range(1, item["pages"] + 1))
        print(key, "pages", len(row["pages"]), "tables", row.get("tables"), row["errors"],
              [p["stage"] for p in row["probes"]], [p["stage"] for p in row["pairs"]])
    probes = [probe for row in rows for probe in row["probes"]]
    pairs = [pair for row in rows for pair in row["pairs"]]
    assert len(probes) == 18 and len(pairs) == 2
    for name in READERS:
        print(name, "pages", Counter(p["status"][name] for row in rows for p in row["pages"]),
              "probes", Counter(p["readers"].get(name, "missing_page") for p in probes))
    print("inspection, deltas, extraction", [(r.get("partial"), r.get("inventory_disagreements"),
                                              r.get("partial_extraction")) for r in rows])
    print("replay", sum(r["replay"] for r in rows), "ingested", sum(r["ingested"] for r in rows))
    print("fragments", sum(r.get("fragments", 0) for r in rows))
    print("first loss or delivery", Counter(p["stage"] for p in probes))
    print("mutation rejected", Counter(p.get("mutation_rejected") for p in probes))
    print("overlapping holds", Counter(k for p in probes for k in p.get("blockers", [])))
    print("pairs", pairs)
    overlap = read(HERE / "overlap.json")
    prior = {r["id"]: r["prior_phrase_documents"] for r in overlap["documents"]}
    for seen in (False, True):
        group = [p for r in rows for p in r["probes"] if bool(prior[r["id"]][p["label"]]) == seen]
        print("phrase previously observed", seen, len(group), Counter(p["stage"] for p in group))


def audit(trial=None):
    sources = selected()
    labels = read(HERE / "labels.json")
    path = HERE / "results.json"
    if trial:
        assert {r.name for r in trial.iterdir() if r.is_dir()} == set(labels)
        rows = []
        for item in sources:
            key = item["id"]
            row = read(trial / key / "outcome.json")
            raw_check(trial, item, labels[key], row)
            rows.append(row)
    else:
        rows = read(path)
    summarize(rows, sources, labels)
    if trial:
        if path.exists():
            assert read(path) == rows
        else:
            with path.open("x", encoding="utf8") as f:
                print(json.dumps(rows, indent=2), file=f)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--trial", type=Path)
    audit(parser.parse_args().trial)
