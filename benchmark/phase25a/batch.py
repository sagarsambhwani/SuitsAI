"""Record counts without source text. Run sequentially in a dedicated process."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from services.inspection import capture_source


def summary(report):
    pages = report["pages"]
    return dict(
        sha256=report["sha256"], pages=len(pages), partial=report["partial"],
        errors=report["errors"], counts=report["page_counts"],
        failed={p["page"]: p["errors"] for p in pages if p["errors"]},
        no_pypdf=[p["page"] for p in pages if p["pypdf_nonspace"] == 0],
        no_pymupdf=[p["page"] for p in pages if p["pymupdf_nonspace"] == 0],
        images=sum(bool(p["images"]) for p in pages),
        without_overlap=sum(any(i["overlaps_text"] is False for i in p["images"] or [])
                            for p in pages),
        image_no_text=[p["page"] for p in pages if p["images"]
                       and p["pypdf_nonspace"] == p["pymupdf_nonspace"] == 0],
        tables=sum(bool(p["tables"]) for p in pages),
        different_sequence=sum(p["difference"] is not None and
                               not p["difference"]["same_sequence"] for p in pages),
        rotated=sum(p["rotation"] not in (0, None) for p in pages))


def run(rows, folder, output):
    if len(set(x["sha256"] for x in rows)) != len(rows):
        raise ValueError("Duplicate source")
    with output.open("x", encoding="utf8") as f:
        for row in rows:
            key = row["id"]
            print(key, file=sys.stderr, flush=True)
            raw = (folder / (key + ".pdf")).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("Source mismatch")
            try:
                report = capture_source(raw)
            except ValueError as exc:
                data = dict(error=str(exc), sha256=row["sha256"])
            else:
                data = summary(report)
            print(json.dumps(dict(id=key, expected=row["pages"], **data)), file=f, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    rows = [row for src in args.manifests for row in json.loads(src.read_bytes())]
    run(rows, args.folder, args.output)
