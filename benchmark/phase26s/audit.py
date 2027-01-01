"""Verify both prompt runs and retain the verdict and quote locations."""
import json
from pathlib import Path

from benchmark.phase26r.audit import assess, totals
from benchmark.phase26r.run import manifest as baseline
from .run import HERE, manifest, passages, pair, sha, hosted


def review(name,model,sources,refs):
    rows = {arm:[] for arm in ('baseline','check')}
    answers = (Path('downloads')/f'26s-{name}.jsonl').read_bytes().splitlines()
    planned = ((meta,source,ref) for i,(source,ref) in enumerate(zip(sources,refs,strict=True),1)
               for meta,_ in pair(i,source))
    for (meta,source,ref),line in zip(planned,answers,strict=True):
        row = json.loads(line)
        if (row['model']!=model or any(row[k]!=v for k,v in meta.items())
                or (name=='groq' and row.get('status')!=200)):
            raise ValueError('Mismatched input')
        result = assess(source,ref,row)
        result.update(meta,response_hash=sha(row['raw'].encode()))
        rows[meta['arm']].append(result)
    return {arm:dict(totals=totals(items),cases=items) for arm,items in rows.items()}


def audit():
    spec = manifest()
    old = baseline()
    if spec['rule']!=old['rule'] or spec['sources']['rule']!=old['sources']['rule']:
        raise ValueError('Different comparison rule')
    sources = list(passages(spec=spec))
    return {name:review(name,model,sources,spec['cases'])
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]}


if __name__=='__main__':
    data = audit()
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,groups in data.items():
        for arm,group in groups.items():
            print(name,arm,group['totals'])
            print([r['verdict'] for r in group['cases']])
