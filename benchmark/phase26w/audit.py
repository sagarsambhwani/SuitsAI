"""Recount both arms with the frozen Phase 26V structured scorer."""
import argparse
import json
from pathlib import Path

from benchmark.phase26v.audit import assess, scores, totals
from .run import HERE, manifest, jobs, hosted


def recount(rows):
    return dict(scores=scores(rows), cases=rows,
                excluding_passive=totals([r for r in rows if r['case']!=3]))


def replay(path,model):
    spec = manifest()
    arms = {'baseline':[], 'constraint':[]}
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(),strict=True):
        row = json.loads(line)
        if (row['model']!=model or any(row.get(k)!=v for k,v in meta.items())
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Input drift')
        ref = spec['cases'][meta['case']-1]
        # V uses the arm name to choose the schema. Both W arms use all six fields.
        result = assess(ref,spec['rules'][ref[0]],dict(row,arm='structured'))
        arms[row['arm']].append(result)
    return {arm:recount(rows) for arm,rows in arms.items()}


def audit(local_only=False):
    return {name:replay(Path('downloads')/f'26w-{name}.jsonl',model)
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]
            if not local_only or name=='local'}


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--local-only',action='store_true')
    data = audit(parser.parse_args().local_only)
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,arms in data.items():
        for arm,run in arms.items():
            s = run['scores']
            print(name,arm,s['all'],s['published']['correct'],run['excluding_passive']['correct'])
            print([r['verdict'] for r in run['cases']])
