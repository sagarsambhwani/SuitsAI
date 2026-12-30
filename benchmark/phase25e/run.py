"""Full private experiment. Acquisition and manual labeling precede this script."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from services.citations import Verifier
from services.extraction import extract_pdf
from services.extraction.inventory import check_inventory
from services.inspection import capture_source
from services.review.documents import ingest
from services.structure import reconstruct
from .score import score

HERE = Path(__file__).parent
READERS = ("pypdf", "pymupdf", "docling")


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    with path.open("x", encoding="utf8") as f:
        print(json.dumps(data, allow_nan=False), file=f)


def selected():
    candidates = read(HERE / "sources.json")
    rows = [r for r in candidates if r["selected"]]
    for group in ("rbi", "bank"):
        eligible = [r for r in candidates if r["group"] == group and "error" not in r and not r["seen"]]
        assert set(r["id"] for r in rows if r["group"] == group) == {
            r["id"] for r in sorted(eligible, key=lambda r: r["pages"])[:3]}
    prior = {r["sha256"] for r in read(HERE.parent / "phase25b/manifest.json")}
    for f in ("phase25b1/cases.json", "phase25c/manifest.json"):
        prior.update(r["source"] for r in read(HERE.parent / f))
    for f in (HERE.parent / "exposure").glob("*.json"):
        prior.update(read(f)["sources"].values())
    assert len(rows) == len({r["sha256"] for r in rows}) == 6
    assert prior.isdisjoint(r["sha256"] for r in rows)
    return rows


def process(root, folder, source, *, resume=False):
    key = source["id"]
    raw = (root / (key + ".pdf")).read_bytes()
    assert len(raw) == source["size"] and sha256(raw).hexdigest() == source["sha256"]
    summary = dict(id=key, errors={}, pages=[], replay=False, ingested=False)
    if resume:
        assert {f.name for f in folder.iterdir()} == {"inventory.json", "readers.json"}
    else:
        folder.mkdir()
    print(key, "inspect", flush=True)
    inventory = report = graph = verifier = document = None
    try:
        inventory = read(folder / "inventory.json") if resume else capture_source(raw)
    except ValueError as exc:
        summary["errors"]["inspection"] = str(exc)
    if inventory:
        assert inventory["sha256"] == source["sha256"]
        if not resume:
            write(folder / "inventory.json", inventory)
        summary.update(inspected=len(inventory["pages"]), partial=inventory["partial"])
        if set(inventory["page_counts"].values()) != {source["pages"]}:
            summary["errors"]["counts"] = "page count mismatch"
    print(key, "extract", flush=True)
    try:
        report = (read(folder / "readers.json") if resume else
                  extract_pdf(raw, readers=READERS, layout_roles=True))
    except ValueError as exc:
        summary["errors"]["extraction"] = str(exc)
    pages = {}
    if report:
        assert report["sha256"] == source["sha256"]
        if not resume:
            write(folder / "readers.json", report)
        pages = {p["page"]: p["outputs"] for p in report["pages"]}
        summary.update(versions=report["versions"], partial_extraction=report["partial"],
                       pages=[dict(number=n, status={r: out["status"] for r, out in outputs.items()})
                              for n, outputs in pages.items()])
        if inventory:
            try:
                delta = check_inventory(inventory, report)
                summary["inventory_disagreements"] = sum(
                    any(value != 0 for value in row["nonspace_delta"].values()) for row in delta)
            except ValueError as exc:
                summary["errors"]["inventory_check"] = str(exc)
        try:
            graph = reconstruct(report)
        except ValueError as exc:
            summary["errors"]["structure"] = str(exc)
    if graph:
        write(folder / "index.json", graph)
        summary.update(fragments=len(graph["fragments"]), tables=len(graph["tables"]),
                       review=dict(Counter(r["reason"] for r in graph["review"])))
        print(key, "replay", flush=True)
        try:
            verifier = Verifier(raw, graph, replay_models=True)
            summary["replay"] = True
        except ValueError as exc:
            summary["errors"]["replay"] = str(exc)
    try:
        document = ingest(key + ".pdf", raw)
        summary["ingested"] = True
    except ValueError as exc:
        summary["errors"]["ingest"] = str(exc)
    print(key, "score", flush=True)
    labels = read(HERE / "labels.json")[key]
    summary.update(score(labels, pages, graph, verifier, document))
    write(folder / "outcome.json", summary)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Use assertions and offline model weights")
    cli = argparse.ArgumentParser()
    cli.add_argument("inputs", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--resume-first", action="store_true", help="Reuse the first inspection and extraction only")
    args = cli.parse_args()
    cases = selected()
    if args.resume_first:
        assert {p.name for p in args.output.iterdir()} == {cases[0]["id"]}
    else:
        args.output.mkdir()
    for i, item in enumerate(cases):
        process(args.inputs, args.output / item["id"], item, resume=args.resume_first and i == 0)
