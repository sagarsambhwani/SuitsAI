"""Diagnostic only. Estimate visible text reuse without changing any trial selection or label."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import pymupdf
from unicodedata import normalize

from .run import HERE, read, selected


def norm(text):
    return "".join(normalize("NFC", text).casefold().split())


def pages(file):
    with pymupdf.open(file) as document:
        text = [norm(p.get_text()) for p in document]
        return [body for body in text if body]


def overlap(inputs, prior):
    selected_sources = selected()
    labels = read(HERE / "labels.json")
    lookup = {(key, name): norm(text) for key in labels for _, name, text in labels[key]["probes"]}
    files = {}
    for folder in prior:
        for path in sorted(folder.glob("*.pdf")):
            files[sha256(path.read_bytes()).hexdigest()] = path
    assert set(files).isdisjoint(r["sha256"] for r in selected_sources)
    history, seen = set(), Counter()
    failures, empty = [], 0
    for digest, path in files.items():
        try:
            text = pages(path)
        except (RuntimeError, ValueError, OSError):
            failures.append(digest)
            continue
        if not text:
            empty += 1
        history.update(sha256(body.encode()).hexdigest() for body in text)
        for target, phrase in lookup.items():
            if any(phrase in page for page in text):
                seen[target] += 1
    result = dict(prior=len(files), unreadable=failures, blank=empty, documents=[])
    for item in selected_sources:
        key = item["id"]
        pdf = inputs / (key + ".pdf")
        assert sha256(pdf.read_bytes()).hexdigest() == item["sha256"]
        current = pages(pdf)
        repeated = sum(sha256(body.encode()).hexdigest() in history for body in current)
        result["documents"].append(dict(id=key, nonblank=len(current), repeated=repeated,
            prior_phrase_documents={name: seen[k, name] for k, name in lookup if k == key}))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("inputs", type=Path)
    cli.add_argument("prior", nargs="+", type=Path)
    args = cli.parse_args()
    result = overlap(args.inputs, args.prior)
    print(result)
    path = HERE / "overlap.json"
    if path.exists():
        assert result == read(path)
    else:
        with path.open("x", encoding="utf8") as stream:
            print(json.dumps(result, indent=2), file=stream)
