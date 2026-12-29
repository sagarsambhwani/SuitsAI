"""Exploratory marker links, added after visual review. Never authoritative."""
import json
import re
from collections import defaultdict

import pymupdf

from .coverage import contains, manifest, source


def links(lines):
    refs, definitions = defaultdict(list), defaultdict(list)
    for i, spans in enumerate(lines):
        line = "".join(text for text, _ in spans).strip()
        start = re.match(r"^(\*|\d{1,2})\s+\S", line)
        if start:
            definitions[start[1]].append((i, line))
        for text, superscript in spans:
            if superscript and re.fullmatch(r"\d{1,2}", text.strip()):
                refs[text.strip()].append((i, line))
        if re.search(r"\S\*", line):
            refs["*"].append((i, line))
    for marker, mentions in refs.items():
        if len(mentions) == len(definitions[marker]) == 1:
            (a, before), (b, after) = mentions[0], definitions[marker][0]
            if a < b:
                yield marker, a, b, before, after


def observe(page):
    lines = [[(s["text"], bool(s["flags"] & 1)) for s in line["spans"]]
             for block in page.get_text("dict", flags=0)["blocks"] for line in block["lines"]]
    return list(links(lines))


if __name__ == "__main__":
    labels = manifest("labels")["notes"]
    for row in manifest("sources") + manifest("fresh"):
        for doc, n, name, (label, marker, note) in labels:
            if row["id"] != doc:
                continue
            with pymupdf.open(source(row)) as pdf:
                candidates = observe(pdf[n - 1])
            print(json.dumps(dict(id=doc, page=n, name=name,
                                  candidates=[[m, a, b] for m, a, b, _, _ in candidates],
                                  matched=any(m == marker and contains(left, [label + marker])
                                              and contains(right, [note])
                                              for m, _, _, left, right in candidates))))
