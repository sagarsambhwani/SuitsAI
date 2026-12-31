"""Recount offline, keeping raw outputs and full quotes local for real passages."""
import json
from collections import Counter
from pathlib import Path

from benchmark.phase26j.engine import trace
from .run import HERE, cases, digest
from .verify import verify, Proposal


def replay(data):
    rows = []
    for (group,key,a,b,gold), (sha,finish,content) in zip(cases(),data,strict=True):
        if sha != digest(a,b):
            raise ValueError('Input drift')
        vote,decision,reason,spans = verify(a,b,content if finish=='stop' else '')
        baseline = trace(a,b).decide(vote,'baseline')[0]
        row = dict(group=group,key=key,request=sha,gold=gold,finish=finish,
                   vote=vote,baseline=baseline,candidate=decision,reason=reason,spans=spans)
        if group in ('new','probe'):
            row['response'] = content
        if spans:
            proposal = Proposal.model_validate_json(content)
            row['unlocated'] = [side+'.'+field for side in spans
                                for field,q in getattr(proposal,side).model_dump().items()
                                if q and field not in spans[side]]
        rows.append(row)
    return rows


def summarize(rows):
    result = {}
    for group in ('new','probe','archive','transfer'):
        items = [r for r in rows if r['group']==group]
        stats = dict(n=len(items), reasons=dict(Counter(r['reason'] for r in items)),
                     retained=sum(r['candidate']==r['baseline']==r['gold']!='unknown'
                                  for r in items))
        for method in ('vote','baseline','candidate'):
            stats[method] = dict(
                correct=sum(r[method]==r['gold']!='unknown' for r in items),
                wrong_gap=sum(r[method]=='conflict'!=r['gold'] for r in items),
                wrong_match=sum(r[method]=='consistent'!=r['gold'] for r in items),
                deferred=sum(r[method]=='unknown' for r in items))
        result[group] = stats
    return result


if __name__=='__main__':
    rows = replay(map(json.loads,Path('downloads/26k.jsonl').read_bytes().splitlines()))
    stats = summarize(rows)
    for name,value in [('traces',rows), ('results',stats)]:
        (HERE/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n', encoding='ascii')
    print(json.dumps(stats))
