"""Write one local inventory without overwriting input or previous reports."""
import argparse
import json
from pathlib import Path

from . import MAX_BYTES, capture_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        with args.pdf.open("rb") as f:
            report = capture_source(f.read(MAX_BYTES + 1))
        data = json.dumps(report, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf8") as f:
            f.write(data + "\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(len(report["pages"]), "pages measured")
    if report["partial"]:
        parser.exit(1, "Incomplete observations. See the report for failures.\n")


if __name__ == "__main__":
    main()
