"""Recount decisions and the presence of the specified evidence independently."""
import json
from pathlib import Path

from benchmark.phase26o.audit import contains
from benchmark.phase26r.audit import totals
from .run import HERE, LABELS, SCHEMA, jobs, manifest, hosted, sha


def assess(ref,rule,row):
    key,_,bank,policy,gold,anchor = ref
    out = dict(case=row['case'],bank=bank,rule=key,expected=gold,
               verdict='invalid',rule_span=False,policy_span=False,
               input=row['input'],output=sha(row['raw'].encode()))
    try:
        obj = json.loads(row['raw'])
    except ValueError:
        return out
    if (row['done_reason']!='stop' or not isinstance(obj,dict) or
            set(obj)!=set(SCHEMA['required']) or obj['verdict'] not in LABELS or
            not all(isinstance(v,str) for v in obj.values())):
        return out
    out['verdict'] = obj['verdict']
    for field,text,term in [('policy',policy,anchor),('rule',rule[1],rule[2])]:
        quote = obj[field+'_quote']
        out[field+'_span'] = contains(text,quote) and contains(quote,term)
    return out


def summarize(rows):
    return {name:totals([r for r in rows if (r['bank']=='draft')==draft])
            for name,draft in [('published',False),('controls',True)]}


def replay(path,model):
    arms = {'baseline':[], 'check':[]}
    spec = manifest()
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(),strict=True):
        row = json.loads(line)
        if (row['model']!=model or any(row.get(k)!=v for k,v in meta.items())
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Mismatched response')
        ref = spec['cases'][meta['case']-1]
        arms[meta['arm']].append(assess(ref,spec['rules'][ref[0]],row))
    return {arm:dict(scores=summarize(rows),cases=rows) for arm,rows in arms.items()}


def audit():
    return {name:replay(Path('downloads')/f'26t-{name}.jsonl',model)
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]}


if __name__=='__main__':
    results = audit()
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    for name,arms in results.items():
        for arm,run in arms.items():
            print(name,arm,run['scores'])
            print([(r['case'],r['verdict'],r['rule_span'] and r['policy_span']) for r in run['cases']])
