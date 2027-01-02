"""Local CLI for deterministic PDF reconstruction + optional visual inspector.

Usage:
    python -m services.reconstruction path/to/doc.pdf [--out DIR] [--doc-key KEY]
                                                      [--no-ocr] [--force] [--viewer]
"""
import argparse
import json
from pathlib import Path

from .engine import reconstruct_document
from .viewer import build_viewer


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconstruct a PDF without LLM calls.")
    parser.add_argument("pdf", help="Path to input PDF")
    parser.add_argument("--out", default=None, help="Cache/artifact root directory (default: data/reconstruction_cache)")
    parser.add_argument("--doc-key", default=None, help="Optional document key prefix")
    parser.add_argument("--no-ocr", action="store_true", help="Disable RapidOCR fallback for scanned pages")
    parser.add_argument("--force", action="store_true", help="Bypass cache and force reconstruction")
    parser.add_argument("--viewer", action="store_true", help="Generate side-by-side local HTML visual inspector")
    parser.add_argument("--viewer-out", default=None, help="Viewer output directory")
    args = parser.parse_args()

    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        raise SystemExit(f"PDF not found: {pdf_path}")

    res = reconstruct_document(
        pdf_path,
        doc_key=args.doc_key,
        enable_ocr=not args.no_ocr,
        cache_dir=args.out,
        force=args.force,
    )
    summary = {
        "artifact_dir": res["artifact_dir"],
        "cache_hit": res["cache_hit"],
        "quality": res["quality"],
    }
    if args.viewer:
        dk = res["canonical"]["doc_key"]
        viewer_path = build_viewer(
            [res["canonical"]],
            {dk: pdf_path},
            out_dir=args.viewer_out or (Path(res["artifact_dir"]) / "viewer"),
        )
        summary["viewer_html"] = str(viewer_path)

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
