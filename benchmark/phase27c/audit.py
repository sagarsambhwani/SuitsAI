"""Score grounded actions once per document and retain problematic variants."""
from collections import Counter
import json
from pathlib import Path
import re

from .pipeline import FIELDS, decode, norm
from .run import panel, jobs, HERE, MODEL
from .gemini import MODEL as HYDROGEN

MODELS = dict(local='LFM3',groq=MODEL,gemini=HYDROGEN)


def matches(item,key,target):
    actual = norm(item.get(key,{}).get('text','')).casefold()
    if not target:
        return not actual
    return bool(re.search(r'(?<!\w)'+re.escape(target.casefold())+r'(?!\w)',actual))


def score(selected,batch,outputs,gold):
    counts = Counter(windows=len(selected['keys']),skipped=selected['skipped'])
    seen,complete,actions = set(),set(),set()
    for key in selected['keys']:
        parts = batch[key][0]
        counts['characters']+=sum(len(p['text']) for p in parts)
        items = outputs[key]
        if items is None:
            counts['invalid']+=1
            continue
        if not items:
            counts['empty']+=1
        for item in items:
            counts['proposed']+=1
            if item is None:
                counts['ungrounded']+=1
                continue
            a = item['action']
            actions.add((a['page'],a['start'],a['end']))
            if len({s['page'] for s in item.values()})>1:
                counts['cross_page']+=1
            if gold is None:
                continue
            candidates = [i for i,ref in enumerate(gold) if matches(item,'action',ref[1])]
            if len(candidates)!=1:
                counts['unmatched']+=1
                continue
            i = candidates[0]
            seen.add(i)
            if all(matches(item,f,t) for f,t in zip(FIELDS,gold[i],strict=True)):
                complete.add(i)
            else:
                counts['incomplete_or_wrong']+=1
    counts['distinct_actions']=len(actions)
    if gold is not None:
        counts.update(expected=len(gold),found=len(seen),complete=len(complete),
                      missed=len(gold)-len(seen))
    return dict(counts)


def replay(data,provider,path):
    subset = provider=='gemini'
    outputs = {}
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(data,subset),strict=True):
        row = json.loads(line)
        if (row['model']!=MODELS[provider] or any(row.get(k)!=v for k,v in meta.items())
                or (provider!='local' and row['status']!=200)):
            raise ValueError('Wrong source or incomplete run')
        key = meta['input']
        parts = data[meta['case']-1][0][2][key][0]
        outputs[key] = decode(parts,row)
    docs = []
    for i,((digest,selected,batch),gold) in enumerate(data,1):
        if subset and i>2:
            break
        docs.append(dict(case=i,source=digest,labelled=gold is not None,
                         arms={a:score(s,batch,outputs,gold) for a,s in selected.items()}))
    return dict(model=MODELS[provider],unique_requests=len(outputs),docs=docs,
                matched=totals(docs[:2]),labelled=totals([d for d in docs if d['labelled']]))


def totals(docs):
    result = {}
    for doc in docs:
        for arm,stats in doc['arms'].items():
            result.setdefault(arm,Counter()).update(stats)
    return result


def audit(providers):
    data = panel()
    return {p:replay(data,p,Path('downloads')/f'27c-{p}.jsonl') for p in providers}


if __name__=='__main__':
    import sys
    results = audit(sys.argv[1:] or MODELS)
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    for name,result in results.items():
        print(name,json.dumps(result['labelled']))
