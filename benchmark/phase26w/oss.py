"""Run and audit GPT-OSS independently. Never substitute a verdict for HTTP 400."""
from collections import Counter
import json
from pathlib import Path
import sys

from .run import HERE, jobs, hosted, STRUCTURED, manifest
from .audit import assess, recount

MODEL = 'openai/gpt-oss-120b'
PHASE = '26w-oss120b'
ARCHIVE = Path('downloads') / f'{PHASE}-groq.jsonl'


def run_extended():
    batch = ((dict(meta,max_completion_tokens=1024),params) for meta,params in jobs())
    hosted.main(batch, PHASE+'-1024', STRUCTURED, model=MODEL, effort='low',
                record_invalid=True, max_completion_tokens=1024)


def run():
    hosted.main(jobs(), PHASE, STRUCTURED, model=MODEL, effort='low', record_invalid=True)


def audit(path, budget=300):
    spec = manifest()
    arms = {'baseline':[], 'constraint':[]}
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(),strict=True):
        row = json.loads(line)
        if row.get('model')!=MODEL or any(row.get(k)!=v for k,v in meta.items()):
            raise ValueError('Input drift')
        if row.get('max_completion_tokens',300)!=budget:
            raise ValueError('Budget mismatch')
        ref = spec['cases'][meta['case']-1]
        status = row['status']
        if status==400 and row.get('error')=='HTTPStatusError':
            # Use the existing invalid-output path for all unanswered jobs.
            response = dict(row,raw='',done_reason='http_400')
        elif status==200 and 'error' not in row:
            response = row
        else:
            raise ValueError('Unexpected provider response')
        result = assess(ref,spec['rules'][ref[0]],dict(response,arm='structured'))
        result['status'] = status
        if status==400:
            result.update(output=None,provider_code=row.get('provider_code'))
        else:
            result.update(completion_tokens=row['completion_tokens'],
                          reasoning_tokens=row.get('reasoning_tokens'))
        arms[meta['arm']].append(result)
    data = {}
    for arm,rows in arms.items():
        valid = [r for r in rows if r['verdict']!='invalid']
        data[arm] = dict(cases=rows, attempted=len(rows), valid=len(valid),
                         finishes=dict(Counter(r['finish'] for r in rows)),
                         scored=recount(valid) if valid else None)
    paired = [a['case'] for a,b in zip(arms['baseline'],arms['constraint'],strict=True)
              if 'invalid' not in (a['verdict'],b['verdict'])]
    return dict(model=MODEL,effort='low',max_completion_tokens=budget,paired_cases=paired,arms=data)


if __name__=='__main__':
    if sys.argv[1:]==['run-1024']:
        run_extended()
    elif sys.argv[1:]==['audit-1024']:
        results = audit(Path('downloads') / f'{PHASE}-1024-groq.jsonl',1024)
        (HERE/'oss120b-1024.json').write_text(json.dumps(results,indent=2)+'\n')
    elif sys.argv[1:]==['run']:
        run()
    elif sys.argv[1:]==['audit']:
        results = audit(ARCHIVE)
        (HERE/'oss120b.json').write_text(json.dumps(results,indent=2)+'\n')
    else:
        raise SystemExit('Choose run, audit, run-1024 or audit-1024')
