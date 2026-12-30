"""Prepare and verify private evidence offline without creating review events."""
import argparse
import json
from pathlib import Path

from . import RELATIONS, Verifier, propose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    make = commands.add_parser("make")
    make.add_argument("index", type=Path)
    make.add_argument("output", type=Path)
    make.add_argument("fragments", nargs="+")
    make.add_argument("--relation", choices=sorted(RELATIONS), default="single")
    make.add_argument("--interval", nargs=2, type=int, metavar=("START", "END"))
    check = commands.add_parser("verify")
    check.add_argument("source", type=Path)
    check.add_argument("index", type=Path)
    check.add_argument("proposal", type=Path)
    check.add_argument("output", type=Path)
    check.add_argument("--replay-models", action="store_true")
    check.add_argument("--evidence-scope", action="store_true",
                       help="Compare local quote evidence with the original page blockers")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output path")
    try:
        index = json.loads(args.index.read_bytes())
        if args.mode == "make":
            selections = args.fragments
            if args.interval:
                if len(selections) != 1:
                    parser.error("One fragment required for --interval")
                selections = [(selections[0], *args.interval)]
            result = propose(index, selections, args.relation)
        else:
            from services.extraction import MAX_BYTES
            with args.source.open("rb") as source:
                raw = source.read(MAX_BYTES + 1)
            proposal = json.loads(args.proposal.read_bytes())
            verifier_type = Verifier
            if args.evidence_scope:
                from .scope import EvidenceVerifier
                verifier_type = EvidenceVerifier
            verifier = verifier_type(raw, index, replay_models=args.replay_models)
            result = verifier.verify_bundle(proposal)
        data = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        with args.output.open("x", encoding="utf8") as f:
            f.write(data + "\n")
    except (KeyError, ValueError, OSError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    if args.mode == "verify":
        if result["blockers"]:
            parser.exit(1, "Reproduced. Review required: " + ", ".join(result["blockers"]) + "\n")
        print("Reproduced. Target document verification still required.")


if __name__ == "__main__":
    main()
