"""Apply a fixed reader configuration. Raw page evidence never belongs in Git."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from services.extraction import MAX_BYTES, NATIVE, READERS, extract_pdf

HERE = Path(__file__).parent
DOCS = Path("downloads/docs")


def read(stem):
    return json.loads((HERE / (stem + ".json")).read_bytes())


def selected():
    pages = {}
    for case in read("known_checks"):
        pages.setdefault(case["id"], set()).add(case["page"])
    for src in read("fresh"):
        if src["size"] <= MAX_BYTES:
            pages[src["id"]] = {1}
    return {key: sorted(nums) for key, nums in pages.items()}


def run(mode, out):
    sample = selected()
    out.mkdir(exist_ok=False, parents=True)
    for row in read("manifest"):
        key = row["id"]
        if mode == "matched" and key not in sample:
            continue
        print(key, flush=True)
        raw = (DOCS / (key + ".pdf")).read_bytes()
        if len(raw) != row["size"] or sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Unexpected PDF bytes")
        try:
            result = extract_pdf(raw, readers=NATIVE if mode == "native" else READERS,
                                 pages=None if mode == "native" else sample[key])
        except ValueError as exc:
            result = dict(sha256=row["sha256"], rejected=str(exc))
        (out / (key + ".json")).write_text(json.dumps(result, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["native", "matched"])
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.mode, args.out)
