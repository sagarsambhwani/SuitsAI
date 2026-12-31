"""Score quoted actions against the precommitted reference."""
from collections import Counter
import json
import re

from .run import HERE, LABELS, cases, jobs, hosted


def contains(text, phrase):
    def clean(value):
        return ' '.join(value.casefold().split())
    return bool(clean(phrase) and re.search(r'(?<!\w)'+re.escape(clean(phrase))+r'(?!\w)',clean(text)))


def decode(row):
    try:
        obj = json.loads(row['raw'])
    except (ValueError, TypeError):
        return None
    if (row.get('done_reason')!='stop' or not isinstance(obj,dict)
            or set(obj)!={'actions'} or not isinstance(obj['actions'],list)):
        return None
    for action in obj['actions']:
        if (not isinstance(action,dict) or set(action)!={'quote','label'}
                or not isinstance(action['quote'],str) or action['label'] not in LABELS):
            return None
    return obj['actions']


def assess(text, gold, actions):
    counts = Counter(passages=1, invalid=int(actions is None), references=len(gold))
    found = {}
    for item in actions or []:
        quote, label = item['quote'], item['label']
        counts['predictions'] += 1
        counts['abstained'] += label=='unclear'
        hits = [anchor for anchor in gold if contains(quote,anchor)]
        if not contains(text,quote):
            reason = 'absent_quote'
        elif not hits:
            reason = 'unanchored'
        elif len(hits)>1:
            reason = 'ambiguous'
        elif hits[0] in found:
            reason = 'duplicate'
        else:
            anchor = hits[0]
            found[anchor] = label
            counts['found'] += 1
            counts['correct'] += gold[anchor]==label
            counts['false_required'] += label=='required' and gold[anchor]!='required'
            continue
        counts[reason] += 1
        counts['unsupported_required'] += label=='required'
    for anchor,label in gold.items():
        if label=='required':
            counts['missing_duty'] += anchor not in found
            counts['misclassified_duty'] += anchor in found and found[anchor]!=label
    counts['exact'] = int(actions is not None and found==gold and len(actions)==len(gold))
    return counts


def replay(path,model):
    rows = map(json.loads,path.read_bytes().splitlines())
    for (meta,_),row,(section,text,gold) in zip(jobs(),rows,cases(),strict=True):
        if (any(row.get(k)!=v for k,v in meta.items()) or row['model']!=model
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Mismatched response')
        yield section,assess(text,gold,decode(row))


if __name__=='__main__':
    for name, model in [('local','LFM3'),('groq',hosted.MODEL)]:
        totals = Counter()
        for section, counts in replay(HERE/f'26o-{name}.jsonl',model):
            totals.update(counts)
            print(section,'exact' if counts['exact'] else 'review')
        print(name,dict(totals))
