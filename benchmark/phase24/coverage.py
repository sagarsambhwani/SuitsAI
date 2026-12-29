"""Score unchanged selection and a separate review-only index. Never infer a join."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import pymupdf
from services.review.core import Document, Page
from services.review.documents import ingest
from services.review.scope import units

HERE = Path(__file__).parent
DATA = Path("downloads/docs")


def manifest(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


def source(row):
    path = DATA / (row["id"] + ".pdf")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("PDF hash mismatch: " + row["id"])
    return path


def compact(text):
    return re.sub(r"\s+", "", text.casefold())


def contains(text, phrases):
    value = compact(text)
    return all(compact(p) in value for p in phrases)


def index(page):
    """Retain verified original spans. Extra context only exposes uncovered text."""
    text = page.text
    spans = list(units(page))
    mask = bytearray(len(text))
    for span in spans:
        if not (0 <= span.start < span.end <= len(text) and
                text[span.start:span.end] == span.text and span.page == page.number):
            raise ValueError("Broken citation")
        mask[span.start:span.end] = bytes([1]) * len(span.text)
    missing = [i for i, ch in enumerate(text) if not mask[i] and not ch.isspace()]
    extra = []
    for pos in missing:
        if extra and pos < extra[-1][1]:
            continue
        start = max(0, pos - 160)
        end = min(start + 1400, len(text))
        extra.append((start, end))
    return spans, missing, extra


def boundary(left, right):
    if right.number != left.number + 1:
        raise ValueError("Nonconsecutive pages")
    return [(left.number, max(0, len(left.text) - 700), len(left.text)),
            (right.number, 0, min(len(right.text), 700))]


def measure(page, probes):
    spans, missing, extra = index(page)
    chars = sum(not c.isspace() for c in page.text)
    checks = {}
    for key, phrases in probes:
        hit = any(contains(s.text, phrases) for s in spans)
        context = any(contains(page.text[a:b], phrases) for a, b in extra)
        checks[key] = [contains(page.text, phrases), hit, hit or context]
    return dict(page=page.number, chars=chars, uncovered=len(missing), units=len(spans),
                review=extra, anchors=checks)


def parse(row, method):
    path = source(row)
    if method == "pypdf":
        return ingest(path.name, path.read_bytes()).read()
    with pymupdf.open(path) as pdf:
        pages = [Page(p.number + 1, p.get_text()) for p in pdf]
    return Document.create(path.name, path.read_bytes(), pages).read()


def audit(row, method, probes):
    record = dict(id=row["id"], reader=method, pages=row["pages"], group=row["group"])
    try:
        pages = parse(row, method)
    except ValueError as exc:
        if str(exc) not in {"Missing source or unreadable page", "Document too large",
                           "Empty or oversized input", "Encrypted or oversized PDF"}:
            raise
        return dict(record, error=str(exc))
    if len(pages) != row["pages"]:
        raise ValueError("Unexpected page count")
    results = [measure(p, [(key, terms) for doc, num, key, terms in probes
                           if doc == row["id"] and num == p.number]) for p in pages]
    return dict(record, details=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["sources", "fresh"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf8") as f:
        for row in manifest(args.split):
            for method in ("pypdf", "pymupdf"):
                probes = manifest("anchors") if args.split == "sources" else manifest("labels")["fresh"]
                result = audit(row, method, probes)
                print(json.dumps(result, separators=(",", ":")), file=f, flush=True)
            print(row["id"], flush=True)
