"""Page, row, note and boundary diagnostics. Labels never enter a reader."""
import argparse
import json
import re
from pathlib import Path

import pymupdf

from .coverage import Page, boundary, compact, contains, manifest, parse, source


def matched_row(grids, phrases):
    # Require consecutive cells, in the original order, within one physical row.
    for grid in grids:
        for row in grid:
            for start in range(len(row) - len(phrases) + 1):
                if all(contains(row[start + i] or "", [phrase]) for i, phrase in enumerate(phrases)):
                    return True
    return False


def note_present(text, terms):
    # Co-presence is a weak test. Never claim that it proves note attribution.
    label, marker, body = terms
    flat = compact(text)
    return (compact(label + marker) in flat and
            any(compact(body) in part[:240] for part in flat.split(compact(marker))[2:]))


def edge(left, right, phrases):
    spans = boundary(left, right)
    slices = [p.text[a:b] for p, (_, a, b) in zip([left, right], spans, strict=True)]
    return all(contains(text, [term]) for text, term in zip(slices, phrases, strict=True))


def docling_page(key, number, folder):
    item = json.loads((folder / f"{key}-{number}.json").read_bytes())
    if item["status"] != "success":
        return "", [], [], item["status"]
    rows = [" ".join(row) for table in item["tables"] for row in table]
    return "\n".join(item["text"] + rows), item["tables"], item["notes"], item["status"]


def inspect(row, tests, folder):
    key = row["id"]
    relevant = [(kind, n, name, terms) for kind, items in tests.items()
                for doc, n, name, terms in items if doc == key]
    if not relevant:
        return
    needed = {n for _, n, _, _ in relevant}
    needed.update(n + 1 for kind, n, _, _ in relevant if kind in ("edges", "separate"))
    for method in ("pypdf", "pymupdf", "docling"):
        pages, grids, notes, status = {}, {}, {}, {}
        if method == "docling":
            for n in sorted(needed):
                body, grids[n], notes[n], status[n] = docling_page(key, n, folder)
                pages[n] = Page(n, body)
        else:
            raw = parse(row, method)
            for n in needed:
                pages[n] = raw[n - 1]
                status[n] = "success" if pages[n].text.strip() else "blank"
            if method == "pymupdf":
                with pymupdf.open(source(row)) as pdf:
                    for n in {n for kind, n, _, _ in relevant if kind in ("tables", "wrong")}:
                        page = pdf[n - 1]
                        grids[n] = [t.extract() for t in page.find_tables().tables]
        result = []
        for kind, n, name, terms in relevant:
            text = pages[n].text
            if kind in ("tables", "wrong"):
                hit = matched_row(grids.get(n, []), terms)
            elif kind in ("edges", "separate"):
                hit = edge(pages[n], pages[n + 1], terms)
            elif kind == "notes":
                hit = note_present(text, terms)
                result.append(["note_label", n, name,
                               any(contains(note, [terms[-1]]) for note in notes.get(n, []))])
            else:
                hit = contains(text, terms)
            result.append([kind, n, name, hit])
        yield dict(id=key, reader=method, status=status, checks=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tests = dict(anchors=manifest("anchors"), **manifest("labels"))
    with args.output.open("x", encoding="utf8") as f:
        for row in manifest("sources") + manifest("fresh"):
            for result in inspect(row, tests, args.folder):
                print(json.dumps(result), file=f, flush=True)
