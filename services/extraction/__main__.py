"""Write a local JSON evidence file. It contains raw text and must stay private."""
import argparse
import json
from pathlib import Path

from . import MAX_BYTES, NATIVE, READERS, extract_pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pages", type=int, nargs="+")
    parser.add_argument("--readers", choices=READERS, nargs="+", default=NATIVE)
    parser.add_argument("--layout-roles", action="store_true", help="Retain Docling row and column header flags")
    parser.add_argument("--inventory", type=Path, help="Check an existing Phase 25A JSON after extraction")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output must be a new file")
    try:
        with args.pdf.open("rb") as f:
            report = extract_pdf(f.read(MAX_BYTES + 1), readers=args.readers, pages=args.pages,
                                 layout_roles=args.layout_roles)
        if args.inventory:
            from .inventory import check_inventory
            report["inventory_check"] = check_inventory(json.loads(args.inventory.read_bytes()), report)
        data = json.dumps(report, allow_nan=False)
        with args.output.open("x", encoding="utf8") as f:
            f.write(data + "\n")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if report["partial"]:
        parser.exit(1, "Partial result. Inspect the individual errors.\n")


if __name__ == "__main__":
    main()
