"""Compare each action with its own earlier result, using the 26P scorer."""
from collections import Counter
import json

from benchmark.phase26p.audit import assess, decode
from .run import HERE, cases, read


def inspect(text,refs,row):
    actions = decode(row)
    counts,notes = assess(text,refs,actions)
    gold = {r[0]:r for r in refs}
    identities = {k:Counter() for k in ('complete','exceptions','required_errors','unmatched')}
    for action,(key,errors) in zip(actions or [],notes):
        extra = any(e in errors for e in ('absent','duplicate','unmatched','merged'))
        if not errors:
            identities['complete'][key] += 1
        if not extra and len(gold[key])==4 and 'exception' not in errors:
            identities['exceptions'][key] += 1
        quote = ' '.join(action['quote'].casefold().split())
        if extra:
            identities['unmatched'][quote] += 1
        if action['label']=='required' and (extra or gold[key][1]!='required'):
            identities['required_errors'][quote] += 1
    return counts,identities,notes


def changes(before,after):
    result = {}
    for kind,old in before.items():
        new = after[kind]
        if new!=old:
            result[kind] = dict(added=list((new-old).elements()),lost=list((old-new).elements()))
    return result


def compare(name,folder=HERE):
    first = read(folder,name)
    second = read(folder,name,first)
    totals = [Counter(),Counter()]
    details = {}
    for (section,text,refs),a,b in zip(cases(),first,second,strict=True):
        runs = [inspect(text,refs,row) for row in (a,b)]
        for total,(counts,_,_) in zip(totals,runs):
            total.update(counts)
        details[section] = dict(changes=changes(runs[0][1],runs[1][1]),
                                first=runs[0][2],review=runs[1][2])
    return dict(first=dict(totals[0]),review=dict(totals[1]),sections=details)


def results():
    return {name:compare(name) for name in ('local','groq')}


if __name__=='__main__':
    data = results()
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,group in data.items():
        print(name,group['first'],group['review'])
        for section,item in group['sections'].items():
            if item['changes']:
                print(section,item['changes'])
