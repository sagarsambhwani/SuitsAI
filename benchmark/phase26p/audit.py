"""Recount strict evidence matches and retain per-action failure reasons."""
from collections import Counter
import json

from benchmark.phase26o.audit import contains
from .run import HERE, LABELS, cases, jobs, hosted


def decode(row):
    try:
        obj = json.loads(row['raw'])
    except (ValueError,TypeError):
        return None
    if (row.get('done_reason')!='stop' or not isinstance(obj,dict)
            or set(obj)!={'actions'} or not isinstance(obj['actions'],list)):
        return None
    for a in obj['actions']:
        if (not isinstance(a,dict) or set(a)!={'actor','label','quote','exception'}
                or not all(isinstance(v,str) for v in a.values()) or a['label'] not in LABELS):
            return None
    return obj['actions']


def assess(text,refs,actions):
    seen = set()
    tally = Counter(invalid=int(actions is None),references=len(refs))
    notes = []
    for item in actions or []:
        quote,label = item['quote'],item['label']
        tally['predictions'] += 1
        tally['abstentions'] += label=='unclear'
        hits = [r for r in refs if contains(quote,r[0])]
        if not contains(text,quote):
            reason = 'absent'
        elif not hits:
            reason = 'unmatched'
        elif len(hits)>1:
            reason = 'merged'
        elif hits[0][0] in seen:
            reason = 'duplicate'
        else:
            key,expected,actor,*exc = hits[0]
            seen.add(key)
            tally['found'] += 1
            who,carve = item['actor'],item['exception']
            checks = dict(label=label==expected,
                          actor=contains(text,who) and contains(who,actor),
                          exception=(contains(text,carve) and contains(carve,exc[0])
                                     if exc else carve==''))
            tally.update({k:int(v) for k,v in checks.items()})
            tally['exception_hit'] += bool(exc) and checks['exception']
            tally['false_duty'] += label=='required' and expected!='required'
            tally['wrong_duty_label'] += label!='required' and expected=='required'
            tally['complete'] += all(checks.values())
            notes.append([key,[k for k,v in checks.items() if not v]])
            continue
        tally[reason] += 1
        tally['extra_required'] += label=='required'
        notes.append([quote,[reason]])
    for key,label,*_ in refs:
        if key not in seen:
            tally['missed_duty'] += label=='required'
            notes.append([key,['missing']])
    tally['exact'] = int(actions is not None and tally['complete']==len(refs)==len(actions))
    return tally,notes


def replay(path,model):
    rows = map(json.loads,path.read_bytes().splitlines())
    totals = Counter()
    review = {}
    for (meta,_),row,(section,text,refs) in zip(jobs(),rows,cases(),strict=True):
        if (any(row.get(k)!=v for k,v in meta.items()) or row['model']!=model
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Mismatched response')
        counts,notes = assess(text,refs,decode(row))
        totals.update(counts)
        review[section] = notes
    return dict(totals=dict(totals),review=review)


def results():
    return {name:replay(HERE/f'26p-{name}.jsonl',model)
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]}


if __name__=='__main__':
    data = results()
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,group in data.items():
        print(name,group['totals'])
