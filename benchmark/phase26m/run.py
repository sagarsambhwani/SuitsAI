"""Reuse 26L's copy arm on eight frozen public passages."""
import hashlib
import json
from pathlib import Path
import sys

from benchmark.phase26l import local, hosted, task
from benchmark.phase26l.audit import assess, MODEL

HERE = Path(__file__).parent


def cases():
    data = (HERE/'cases.json').read_text()
    if hashlib.sha256(data.encode()).hexdigest()!='91e6008cd9f12d10c0beebe71eb63181b9f5d6fa29ff88da38e5a1d7df1b36c9':
        raise ValueError('Unexpected source or labels')
    return json.loads(data)


def jobs():
    inputs = [(text,) for _,text,*_ in cases()]
    return [(m,p) for m,p in task.jobs(inputs) if m['arm']=='copy']


def score(path, model):
    rows = map(json.loads,path.read_bytes().splitlines())
    results = []
    for (meta,_),row,(section,*case) in zip(jobs(),rows,cases(),strict=True):
        if (row.get('model')!=model or any(row.get(k)!=v for k,v in meta.items())
                or 'raw' not in row or (model==MODEL and row.get('status')!=200)):
            raise ValueError('Mismatched run')
        results.append(dict(section=section,**assess(row,case)))
    return results


if __name__=='__main__':
    mode = sys.argv[1] if len(sys.argv)>1 else 'score'
    if mode=='local':
        local.main(jobs(),'26m')
    elif mode=='groq':
        hosted.main(jobs(),'26m')
    elif mode=='score':
        for name,model in [('local','LFM3'),('groq',MODEL)]:
            rows = score(HERE/f'26m-{name}.jsonl',model)
            print(name, sum(r['exact'] for r in rows),sum(len(r['present_hits']) for r in rows),
                  sum(len(r['spurious']) for r in rows),sum(r['invalid'] for r in rows))
            for r in rows:
                print(r['section'],r['missed'])
    else:
        raise SystemExit('Use local, groq or score')
