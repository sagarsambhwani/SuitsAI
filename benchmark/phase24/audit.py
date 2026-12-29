"""Offline integrity checks and counts. Run with python -m benchmark.phase24.audit."""
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
READERS = ("pypdf", "pymupdf")


def read(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


def log(name):
    return [json.loads(s) for s in (HERE / (name + ".jsonl")).read_bytes().splitlines()]


def summarize(rows):
    pages = [p for r in rows for p in r.get("details", [])]
    probes = [v for p in pages for v in p["anchors"].values()]
    total = sum(p["chars"] for p in pages)
    return dict(files=len(rows), errors=sum("error" in r for r in rows),
                pages=len(pages), empty=sum(p["units"] == 0 for p in pages),
                covered=round(100 * (1 - sum(p["uncovered"] for p in pages) / total), 2),
                windows=sum(len(p["review"]) for p in pages),
                probes=[sum(z) for z in zip(*probes)])


def audit():
    docs = read("sources") + read("fresh")
    assert len({x["sha256"] for x in docs}) == len({x["id"] for x in docs}) == 68
    labels = dict(anchors=read("anchors"), **read("labels"))
    values = {}
    for split, experiment, kind in [("sources", "regression", "anchors"), ("fresh", "holdout", "fresh")]:
        records = log(experiment)
        assert len(records) == 2 * len(read(split))
        for reader in READERS:
            rows = [r for r in records if r["reader"] == reader]
            for row, doc in zip(rows, read(split), strict=True):
                assert all(row[k] == doc[k] for k in ("id", "pages", "group"))
                if "error" in row:
                    assert "details" not in row
                    continue
                assert len(row["details"]) == doc["pages"]
                for i, p in enumerate(row["details"], 1):
                    assert p["page"] == i and 0 <= p["uncovered"] <= p["chars"]
                    assert all(0 <= a < b <= a + 1400 for a, b in p["review"])
                    for name, (raw, selected, context) in p["anchors"].items():
                        assert selected <= context <= raw
                        values[reader, row["id"], i, name] = raw
            assert sum(1 for r, doc, _, _ in values if r == reader and
                       doc in {x["id"] for x in rows}) == len(labels[kind])
            print(split, reader, summarize(rows))
            if split == "sources":
                print("RBI", reader, summarize([r for r in rows if r["group"] == "rbi"]))
    expected = Counter((d, kind, n, name) for kind, cases in labels.items()
                       for d, n, name, _ in cases)
    expected.update((d, "note_label", n, name) for d, n, name, _ in labels["notes"])
    for reader in (*READERS, "docling"):
        checks, stats = Counter(), defaultdict(list)
        for row in log("structure"):
            if row["reader"] != reader:
                continue
            assert all(s == "success" for s in row["status"].values())
            for kind, n, name, hit in row["checks"]:
                checks[row["id"], kind, n, name] += 1
                stats[kind].append(hit)
                if reader in READERS and kind in ("fresh", "anchors"):
                    assert values[reader, row["id"], n, name] == hit
        assert expected == checks
        print(reader, {k: (sum(v), len(v)) for k, v in stats.items()})
    ocr = log("ocr")
    assert len(ocr) == len({x["id"] for x in ocr}) == 15
    assert {x["id"] for x in ocr if x["group"] == "scan"} == {
        r["id"] for r in log("regression") if "error" in r}
    assert {x["id"]: len(x["hits"]) for x in ocr if x["group"] != "scan"} == {
        s["file"]: s["count"] for s in read("external")["samples"]}
    for group in ("scan", "book", "research_report"):
        hits = [v for r in ocr if r["group"] == group for v in r["hits"]]
        print(group, sum(hits), len(hits))
    notes = log("notes")
    assert [(x["id"], x["page"], x["name"]) for x in notes] == [
        (d, n, k) for d, n, k, _ in labels["notes"]]
    print("Exploratory note links", sum(x["matched"] for x in notes), len(notes))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    audit()
