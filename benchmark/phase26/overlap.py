"""Check normalized extractable page and phrase reuse separately from source hashes."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from benchmark.phase25e.overlap import norm, pages
from .run import HERE, fresh_sources, read


def overlap(inputs, prior):
    files = {sha256(path.read_bytes()).hexdigest(): path
             for folder in prior for path in sorted(folder.glob("*.pdf"))}
    selected = fresh_sources()
    assert set(files).isdisjoint(r["sha256"] for r in selected)
    labels = read(HERE / "labels.json")
    phrases = {(k, name): norm(t) for k in labels for _, name, t in labels[k]["probes"]}
    history, seen, failures, empty = set(), Counter(), [], 0
    for digest, path in files.items():
        try:
            text = pages(path)
        except (RuntimeError, ValueError, OSError):
            failures.append(digest)
            continue
        empty += int(not text)
        history.update(sha256(body.encode()).hexdigest() for body in text)
        for target, phrase in phrases.items():
            if any(phrase in page for page in text):
                seen[target] += 1
    results = []
    for item in selected:
        key = item["id"]
        pdf = inputs / (key + ".pdf")
        assert sha256(pdf.read_bytes()).hexdigest() == item["sha256"]
        current = pages(pdf)
        results.append(dict(id=key, nonblank=len(current),
            repeated=sum(sha256(body.encode()).hexdigest() in history for body in current),
            prior_phrase_documents={name: seen[k, name] for k, name in phrases if k == key}))
    return dict(prior=len(files), unreadable=sorted(failures), blank=empty, documents=results)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("inputs", type=Path)
    cli.add_argument("prior", nargs="+", type=Path)
    args = cli.parse_args()
    result = overlap(args.inputs, args.prior)
    print(result)
    assert result == read(HERE / "overlap.json")
