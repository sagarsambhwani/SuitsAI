"""Post-trial diagnostic only. Count existing alignments without changing eligibility."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .run import HERE, read, selected


def covering(graph, n, term):
    """Is the exact native interval inside one uniquely mapped fragment per reader?"""
    source = graph["fragments"][f"{n}:pypdf:0"]["text"]
    start = source.index(term)
    assert start == source.rindex(term)
    end = start + len(term)
    readers = set()
    for node in graph["fragments"].values():
        mapping = node.get("canonical", {})
        if node["page"] != n or mapping.get("status") != "unique":
            continue
        if mapping["start"] <= start and mapping["end"] >= end and term in node["text"]:
            readers.add(node["reader"])
    return sorted(readers)


def inspect(trial):
    labels = read(HERE / "labels.json")
    observed = {row["id"]: row for row in read(HERE / "results.json")}
    results = []
    for case in selected():
        key = case["id"]
        graph = read(trial / key / "index.json")
        assert graph["source"] == case["sha256"]
        for label, result in zip(labels[key]["probes"], observed[key]["probes"], strict=True):
            n, name, term = label
            if result["stage"] == "hold":
                results.append(dict(id=key, page=n, label=name, readers=covering(graph, n, term)))
    return results


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("trial", type=Path)
    rows = inspect(parser.parse_args().trial)
    print(Counter(tuple(r["readers"]) for r in rows))
    path = HERE / "local.json"
    if path.exists():
        assert read(path) == rows
    else:
        with path.open("x", encoding="utf8") as f:
            print(json.dumps(rows, indent=2), file=f)
