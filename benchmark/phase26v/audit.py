"""Assess the model's evidence separately from its verdict."""
import json
from pathlib import Path
from benchmark.phase26o.audit import contains
from benchmark.phase26t.audit import assess as assess_quotes, summarize, totals
from .run import HERE, ROLES, KEYS, SCHEMA, manifest, jobs, schema, hosted, sha


def assess(ref,rule,row):
    key,bank,text,gold,anchor,expected = ref
    try:
        obj = json.loads(row['raw'])
    except ValueError:
        obj = None
    valid = (row['done_reason']=='stop' and isinstance(obj,dict)
             and set(obj)==set(schema(row)['required'])
             and all(isinstance(v,str) for v in obj.values())
             and obj['verdict'] in SCHEMA['properties']['verdict']['enum'])
    subset = {k:obj[k] for k in SCHEMA['required']} if valid else {}
    result = assess_quotes([key,rule[0],bank,text,gold,anchor],rule,
                           dict(row,raw=json.dumps(subset)))
    result.update(output=sha(row['raw'].encode()),finish=row['done_reason'])
    if row['arm']=='structured':
        fields = {}
        for side,source,targets in [('rule',rule[1],rule[3]),('policy',text,expected)]:
            for role,term in zip(ROLES,targets,strict=True):
                field = side+'_'+role
                value = obj[field] if valid else ''
                fields[field] = valid and (contains(source,value) and contains(value,term)
                                           if term else value=='')
        result.update(fields=fields,complete=all(fields.values()))
    return result


def scores(rows):
    stats = dict(**summarize(rows),all=totals(rows),
                 deferred=sum(r['verdict']=='insufficient' for r in rows))
    if 'fields' in rows[0]:
        stats['fields'] = {k:sum(r['fields'][k] for r in rows) for k in KEYS}
        for complete in (True,False):
            for correct in (True,False):
                name = ('complete' if complete else 'incomplete')+('_right' if correct else '_wrong')
                stats[name] = [r['case'] for r in rows if r['complete']==complete
                               and (r['expected']==r['verdict'])==correct]
    return stats


def replay(path,model):
    spec = manifest()
    arms = {'baseline':[],'structured':[]}
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(),strict=True):
        row = json.loads(line)
        if (row['model']!=model or any(row.get(k)!=v for k,v in meta.items())
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Input drift')
        ref = spec['cases'][meta['case']-1]
        arms[row['arm']].append(assess(ref,spec['rules'][ref[0]],row))
    return {k:dict(scores=scores(v),cases=v) for k,v in arms.items()}


def audit():
    return {name:replay(Path('downloads')/f'26v-{name}.jsonl',model)
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]}


if __name__=='__main__':
    data = audit()
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,arms in data.items():
        for arm,run in arms.items():
            print(name,arm,run['scores'])
            print([r['verdict'] for r in run['cases']])
