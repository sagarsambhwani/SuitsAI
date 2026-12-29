"""Build a private side index from Phase 25B extraction JSON."""
import argparse
import json
from pathlib import Path

from . import reconstruct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = reconstruct(json.loads(args.input.read_bytes()))
        data = json.dumps(result, ensure_ascii=False, allow_nan=False)
        with args.output.open("x", encoding="utf8") as f:
            f.write(data + "\n")
    except (KeyError, TypeError, ValueError, OSError, IndexError) as exc:
        parser.error(str(exc))
    print(f'{len(result["pages"])} pages, {len(result["fragments"])} fragments, '
          f'{len(result["tables"])} tables, {len(result["review"])} review items')


if __name__ == "__main__":
    main()
