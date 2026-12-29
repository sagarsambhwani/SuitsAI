"""Audit page-level multisets of text, shape and left-to-right neighbors."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from xml.etree import ElementTree

from services.structure import reconstruct
from .run import DATA, HERE, digest, read


def compact(value):
    return "".join(value.split())


def measurements():
    return {key: Counter() for key in ("text", "shape", "neighbors")}


def reference(root, page):
    scores = measurements()
    for region in root.findall("./table/region"):
        if int(region.attrib["page"]) != page:
            continue
        lines = defaultdict(list)
        for cell in region.findall("cell"):
            text = compact(cell.findtext("content") or "")
            if not text:
                continue
            attr = cell.attrib
            x, y = int(attr["start-col"]), int(attr["start-row"])
            last_x = int(attr.get("end-col", attr.get("col-end", x)))
            last_y = int(attr.get("end-row", y))
            assert x <= last_x and y <= last_y
            scores["text"][text] += 1
            scores["shape"][text, last_y-y+1, last_x-x+1] += 1
            for row in range(y, last_y+1):
                lines[row].append((x, text))
        for line in lines.values():
            values = [text for _, text in sorted(line, key=lambda item: item[0])]
            scores["neighbors"].update(zip(values, values[1:]))
    return scores


def predicted(graph, page):
    scores = measurements()
    for table in graph["tables"]:
        if table["page"] != page:
            continue
        values = {}
        for key in table["cells"]:
            node = graph["fragments"][key]
            txt = compact(node["text"])
            if txt:
                values[key] = txt
                a, b = node["span"]["rows"]
                c, d = node["span"]["columns"]
                scores["text"][txt] += 1
                scores["shape"][txt, b-a, d-c] += 1
        for row in table["rows"]:
            if not row["conflict"]:
                sequence = [values[i] for i in row["cells"] if i in values]
                scores["neighbors"].update(zip(sequence, sequence[1:]))
    return scores


def compare(truth, guess):
    return {key: dict(hit=(items & guess[key]).total(), reference=items.total(),
                      predicted=guess[key].total()) for key, items in truth.items()}


def check_graph(doc):
    graph = reconstruct(doc)
    assert graph["source"] == doc["sha256"]
    fragments = graph["fragments"]
    count = 0
    for p in doc["pages"]:
        for name, output in p["outputs"].items():
            for i, span in enumerate(output.get("spans", [])):
                node = fragments[f'{p["page"]}:{name}:{i}']
                assert span == node["span"]
                assert node["text"] == output["text"][span["start"]:span["end"]]
                count += 1
    assert len(fragments) == count
    for item in graph["review"]:
        assert all(i in fragments for i in item.get("fragments", []))
    for tab in graph["tables"]:
        assert set(tab["cells"]) == {k for r in tab["rows"] for k in r["cells"]}
        for binding in tab["bindings"]:
            assert {binding["cell"], *binding["headers"]} <= set(tab["cells"])
    return graph


def evaluate(cases):
    results = []
    assert {p.stem for p in (DATA / "readers").glob("*.json")} == {r["id"] for r in cases}
    for c in cases:
        name = c["id"]
        data = read(DATA / "readers" / (name + ".json"))
        xml = (DATA / "inputs" / (name + ".xml")).read_bytes()
        assert digest(xml) == c["labels"]
        assert data["sha256"] == c["source"] == digest((DATA / "inputs" / (name + ".pdf")).read_bytes())
        root = ElementTree.fromstring(xml)
        if "rejected" in data:
            graph = None
        else:
            assert [p["page"] for p in data["pages"]] == c["pages"]
            graph = check_graph(data)
        for n in c["pages"]:
            row = dict(id=name, page=n, split=c["split"])
            if graph is None:
                row.update(status="rejected", error=data["rejected"], bindings=0, tables=0)
            else:
                page = next(p for p in graph["pages"] if p["page"] == n)
                layout = page["readers"]["docling"]
                tables = [t for t in graph["tables"] if t["page"] == n]
                row.update(status=layout["status"], versions=data["versions"], tables=len(tables),
                           bindings=sum(len(t["bindings"]) for t in tables),
                           readers={k: v["status"] for k, v in page["readers"].items()})
                if "error" in layout:
                    row["error"] = layout["error"]
            guess = predicted(graph, n) if graph else measurements()
            row["scores"] = compare(reference(root, n), guess)
            results.append(row)
    return results


def regression(folder):
    expected = [json.loads(line) for line in (HERE.parent / "phase25b/matched.jsonl").read_bytes().splitlines()]
    manifest = {c["id"]: c["sha256"] for c in read(HERE.parent / "phase25b/manifest.json")}
    result = []
    for row in expected:
        key = row["id"]
        data = read(folder / (key + ".json"))
        assert data["sha256"] == manifest[key]
        assert [p["page"] for p in data["pages"]] == [p["page"] for p in row["details"]]
        g = check_graph(data)
        result.append(dict(id=key, pages=len(g["pages"]), fragments=len(g["fragments"]),
                           sections=len(g["sections"]), tables=len(g["tables"]), notes=len(g["notes"]),
                           review=dict(Counter(r["reason"] for r in g["review"]))))
    return result


def summarize(cases, rows):
    assert [(r["id"], r["page"], r["split"]) for r in rows] == [
        (c["id"], p, c["split"]) for c in cases for p in c["pages"]]
    for split in ("eu", "us", "all"):
        group = [r for r in rows if split == "all" or r["split"] == split]
        print(split, Counter(r["status"] for r in group), "tables", sum(r["tables"] for r in group),
              "bindings", sum(r["bindings"] for r in group))
        for label in measurements():
            stats = Counter()
            for row in group:
                entry = row["scores"][label]
                assert 0 <= entry["hit"] <= min(entry["predicted"], entry["reference"])
                if row["status"] != "ok":
                    assert not entry["predicted"]
                stats.update(entry)
            print(label, dict(stats))
    for r in rows:
        print(r["id"], r["status"], r["tables"], *r["scores"]["neighbors"].values())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--matched", type=Path)
    args = parser.parse_args()
    cases = read(HERE / "manifest.json")
    path = HERE / "results.json"
    results = evaluate(cases) if args.raw else read(path)
    summarize(cases, results)
    if args.raw:
        if path.exists():
            assert read(path) == results
        else:
            with path.open("x", encoding="utf8") as f:
                print(json.dumps(results, indent=2), file=f)
    if args.matched:
        rows = regression(args.matched)
        print({k: sum(row[k] for row in rows) for k in ("pages", "fragments", "tables", "sections", "notes")})
        print(sum((Counter(r["review"]) for r in rows), Counter()))
        target = HERE / "regression.json"
        if target.exists():
            assert read(target) == rows
        else:
            with target.open("x", encoding="utf8") as f:
                print(json.dumps(rows, indent=2), file=f)
