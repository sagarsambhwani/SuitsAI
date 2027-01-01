"""Verify source spans separately from the comparison verdict."""
import json
import re
from pathlib import Path
from .run import HERE, FIELDS, LABELS, manifest, sha, job, passages, hosted

AMOUNTS = {'Minimum Amount':'$275','Large-Deposit Threshold':'$6,725',
           'New-Account Amount':'$6,725','Cash Withdrawal Amount':'$550'}


def locate(text,quote,amount,base):
    quote = ' '.join(quote.split())
    if not re.search(re.escape(amount)+r'(?!\d|[.,]\d)',quote):
        return None
    suffix = r'(?!\d|[.,]\d)' if quote.endswith(amount) else ''
    match = re.search(re.escape(quote)+suffix,text,re.I)
    if match:
        return [base+match.start(),base+match.end()]
    return None


def assess(source,ref,row):
    name,page,start,_,topic,gold,money = ref
    result = dict(bank=name,page=page,parameter=topic,expected=gold,
                  verdict='invalid',rule_span=None,policy_span=None)
    try:
        obj = json.loads(row['raw'])
    except (ValueError,TypeError):
        return result
    if (row['done_reason']!='stop' or not isinstance(obj,dict) or set(obj)!=set(FIELDS)
            or not all(isinstance(v,str) for v in obj.values()) or obj['verdict'] not in LABELS):
        return result
    result['verdict'] = obj['verdict']
    rule = source['regulation']
    amount = AMOUNTS[topic]
    a = rule.index(topic)
    b = rule.index(amount,a)+len(amount)
    if topic.casefold() in obj['rule_quote'].casefold():
        result['rule_span'] = locate(rule[a:b],obj['rule_quote'],amount,manifest()['rule'][1]+a)
    result['policy_span'] = locate(source['policy'],obj['policy_quote'],money,start)
    return result


def totals(rows):
    def count(test):
        return sum(bool(test(r)) for r in rows)
    return dict(correct=count(lambda r:r['verdict']==r['expected']),
                invalid=count(lambda r:r['verdict']=='invalid'),
                missed_gap=count(lambda r:r['expected']=='gap'!=r['verdict']),
                false_gap=count(lambda r:r['verdict']=='gap'!=r['expected']),
                unsupported_alignment=count(lambda r:r['verdict']=='aligned'!=r['expected']),
                rule=count(lambda r:r['rule_span']),policy=count(lambda r:r['policy_span']),
                both=count(lambda r:r['rule_span'] and r['policy_span']),
                supported=count(lambda r:r['verdict']==r['expected'] and r['rule_span'] and r['policy_span']))


def audit():
    sources = list(passages())
    result = {}
    for name,model in [('local','LFM3'),('groq',hosted.MODEL)]:
        rows = []
        responses = map(json.loads,(Path('downloads')/f'26r-{name}.jsonl').read_bytes().splitlines())
        for i,(source,ref,row) in enumerate(zip(sources,manifest()['cases'],responses,strict=True),1):
            meta,_ = job(i,source)
            if (row['model']!=model or any(row[k]!=v for k,v in meta.items())
                    or (name=='groq' and row.get('status')!=200)):
                raise ValueError('Run drift')
            rows.append(dict(assess(source,ref,row),input_hash=meta['input'],response_hash=sha(row['raw'].encode())))
        result[name] = dict(totals=totals(rows),cases=rows)
    return result


if __name__=='__main__':
    data = audit()
    (HERE/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,row in data.items():
        print(name,row['totals'])
