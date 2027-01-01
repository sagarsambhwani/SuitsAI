"""Run the frozen Phase 26W panel independently on GPT-OSS."""
import json
from pathlib import Path
import sys

from .run import HERE, jobs, hosted, STRUCTURED
from .audit import replay

MODEL = 'openai/gpt-oss-120b'
PHASE = '26w-oss120b'
ARCHIVE = Path('downloads') / f'{PHASE}-groq.jsonl'


def run():
    hosted.main(jobs(), PHASE, STRUCTURED, model=MODEL, effort='low')


if __name__=='__main__':
    if sys.argv[1:]==['run']:
        run()
    elif sys.argv[1:]==['audit']:
        results = {MODEL:replay(ARCHIVE, MODEL)}
        (HERE/'oss120b.json').write_text(json.dumps(results,indent=2)+'\n')
    else:
        raise SystemExit('Choose run or audit')
