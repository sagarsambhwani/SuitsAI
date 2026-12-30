"""Check reuse of extractable text across the earlier PDF collections."""
import argparse
from pathlib import Path
import json

from benchmark.phase25e.overlap import pages, norm
from .run import HERE, digest, documents, read


def overlap(root, prior):
    cases = list(documents(root))
    sources = set(read("../exposure/phase26c.json")["sources"].values())
    matched = {k: dict(full_window=0, focus=0) for k, *_ in cases}
    needles = {k: (norm(" ".join(lines)), norm(focus)) for k, focus, lines, _ in cases}
    files = {digest(f.read_bytes()): f for folder in prior for f in folder.rglob("*.pdf")}
    assert files and set(files).isdisjoint(sources)
    blank, unreadable = 0, []
    for h, f in files.items():
        try:
            text = pages(f)
        except (ValueError, OSError, RuntimeError):
            unreadable.append(h)
            continue
        blank += int(not text)
        for k, (window, focus) in needles.items():
            matched[k]["full_window"] += int(any(window in p for p in text))
            matched[k]["focus"] += int(any(focus in p for p in text))
    return dict(distinct_files=len(files), blank=blank, unreadable=sorted(unreadable), matches=matched)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("prior", type=Path, nargs="+")
    args = cli.parse_args()
    report = overlap(args.root, args.prior)
    print(report)
    path = HERE / "overlap.json"
    if path.exists():
        assert report == read("overlap.json")
    else:
        with path.open("x", encoding="utf8") as f:
            print(json.dumps(report, indent=2), file=f)
