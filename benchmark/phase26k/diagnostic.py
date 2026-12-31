"""Post-run field annotations for the synthetic contrasts only."""
import json
from collections import Counter
from .run import HERE, FIELDS
from .verify import verify


def references():
    cases = json.loads((HERE/'cases.json').read_bytes())
    annotations = json.loads((HERE/'reference.json').read_bytes())
    for (a,b,label), (*values,changes,same) in zip(cases,annotations,strict=True):
        rule = dict(zip(FIELDS,values,strict=True))
        yield a,b,label,dict(rule=rule,policy=rule|changes,same_obligation=same)


def diagnostic(rows):
    counts = Counter()
    actors = []
    for (a,b,label,ref),row in zip(references(),rows,strict=True):
        data = json.loads(row['response']) if row['finish']=='stop' else {}
        for side in ('rule','policy'):
            for field,value in ref[side].items():
                if value:
                    counts[field+'_total'] += 1
                    if data.get(side,{}).get(field,'').casefold()==value.casefold():
                        counts[field+'_exact'] += 1
            actor = data.get(side,{}).get('actor','')
            if actor and actor.casefold().removeprefix('the ') == ref[side]['actor'].casefold().removeprefix('the '):
                actors.append(actor)
        for name,vote in [('fields',row['vote']),('fields_and_vote',label)]:
            raw = json.dumps(dict(ref,relation=vote))
            _,result,_,_ = verify(a,b,raw)
            counts[name+'_correct'] += result==label!='unknown'
            counts[name+'_wrong'] += result!='unknown' and result!=label
    counts['actor_including_bare_nouns'] = len(actors)
    return dict(counts)


if __name__=='__main__':
    rows = json.loads((HERE/'traces.json').read_bytes())
    print(diagnostic([r for r in rows if r['group']=='new']))
