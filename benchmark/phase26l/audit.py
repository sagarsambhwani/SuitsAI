"""Score both providers against a single frozen reference."""
import json
from pathlib import Path
import re
from benchmark.phase26groq.run import MODEL
from .task import cases, jobs, FIELDS, HERE


def norm(value):
    return ' '.join(value.split()).casefold().rstrip('.,;:!?')


def decode(text, arm, value):
    if not isinstance(value,str):
        return None
    if value=='':
        return ''
    if arm=='select':
        m = re.fullmatch(r'([1-9]\d{0,3})-([1-9]\d{0,3})',value.strip())
        if not m:
            return None
        start,end = map(int,m.groups())
        words = text.split()
        if not 1<=start<=end<=len(words):
            return None
        value = ' '.join(words[start-1:end])
    return norm(value) or None


def assess(row,case):
    text,*gold = case
    try:
        obj = json.loads(row['raw'])
    except (TypeError,ValueError):
        obj = None
    if (row.get('done_reason')!='stop' or not isinstance(obj,dict)
            or set(obj)!=set(FIELDS)):
        obj = {}
    values = [decode(text,row['arm'],obj.get(f)) for f in FIELDS]
    hits = [value==norm(ref) for value,ref in zip(values,gold,strict=True)]
    return dict(case=row['case'],exact=all(hits),invalid=None in values,
                present_hits=[f for f,h,g in zip(FIELDS,hits,gold) if g and h],
                spurious=[f for f,g in zip(FIELDS,gold) if not g and obj.get(f)],
                missed=[f for f,h in zip(FIELDS,hits) if not h])


def score(rows,model):
    refs = cases()
    groups = {'copy':[], 'select':[]}
    for (meta,_),row in zip(jobs(),rows,strict=True):
        if (any(row[k]!=v for k,v in meta.items()) or row['model']!=model
                or 'error' in row or 'raw' not in row
                or (model==MODEL and row.get('status')!=200)):
            raise ValueError('Incomplete or mismatched response')
        groups[row['arm']].append(assess(row,refs[row['case']-1]))
    result = {}
    for arm,items in groups.items():
        result[arm] = dict(exact=sum(x['exact'] for x in items),
                           invalid=sum(x['invalid'] for x in items),
                           spurious=sum(len(x['spurious']) for x in items),
                           hits={f:sum(f in x['present_hits'] for x in items) for f in FIELDS},
                           exact_ids=[x['case'] for x in items if x['exact']])
    result['paired'] = paired(result['copy'],result['select'])
    return result


def paired(a,b):
    x,y = set(a['exact_ids']),set(b['exact_ids'])
    return dict(first_only=sorted(x-y),second_only=sorted(y-x),both=sorted(x&y),
                neither=sorted(set(range(1,len(cases())+1))-x-y))


def audit(folder):
    totals = {f:sum(bool(row[i]) for row in cases()) for i,f in enumerate(FIELDS,1)}
    data = dict(present=totals)
    for provider,model in [('local','LFM3'),('groq',MODEL)]:
        path = folder/('26l-'+provider+'.jsonl')
        data[provider] = score(map(json.loads,path.read_bytes().splitlines()),model)
    data['local_vs_groq'] = {a:paired(data['local'][a],data['groq'][a])
                             for a in ('copy','select')}
    return data


if __name__=='__main__':
    results = audit(HERE)
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results))
