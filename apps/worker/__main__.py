"""Run the existing local pipeline without copying its implementation."""
import argparse
from pathlib import Path
from benchmark.phase28.__main__ import run


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Create a local review in data/runs')
    parser.add_argument('regulation',type=Path)
    parser.add_argument('policy',type=Path)
    parser.add_argument('run_id')
    args = parser.parse_args()
    if not args.run_id.isascii() or not args.run_id.replace('-', '').isalnum():
        parser.error('Use letters, digits and hyphens for the run ID')
    target = Path(__file__).resolve().parents[2]/'data'/'runs'/args.run_id
    run(args.regulation,args.policy,target)
    print(target/'review.json')
