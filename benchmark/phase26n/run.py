"""Paired single-label classification of public excerpts."""
import hashlib
import json
from pathlib import Path
import sys

from benchmark.phase26l import hosted, local

HERE = Path(__file__).parent
LABELS = ['required','permitted','unclear']
SCHEMA = dict(type='object',properties=dict(label=dict(type='string',enum=LABELS)),
              required=['label'],additionalProperties=False)
PROMPT = """Classify only the target action from the provided passage.
required = the passage imposes a duty to take that action under the stated conditions.
permitted = the passage expressly allows that action as an option.
unclear = neither is established for that actor, action and circumstances.
Use only this text. Return JSON with one field named label."""


def cases():
    data = (HERE/'cases.json').read_text()
    if hashlib.sha256(data.encode()).hexdigest()!='3721dcc6c6de78f499015e6c28e05763ee109c7a72ab7a4588efedde94dbecf8':
        raise ValueError('Changed cases')
    return json.loads(data)


def jobs():
    for i,(_,text,target,_) in enumerate(cases(),1):
        messages = [dict(role='system',content=PROMPT),
                    dict(role='user',content=json.dumps(dict(passage=text,target=target)))]
        params = dict(messages=messages,temperature=0,seed=26)
        digest = hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        yield dict(case=i,input=digest),params


def decode(row):
    try:
        obj = json.loads(row['raw'])
    except (ValueError,TypeError):
        return 'invalid'
    if (row.get('done_reason')=='stop' and isinstance(obj,dict)
            and set(obj)=={'label'} and obj['label'] in LABELS):
        return obj['label']
    return 'invalid'


def replay(path, model):
    rows = map(json.loads,path.read_bytes().splitlines())
    for (meta,_),row in zip(jobs(),rows,strict=True):
        if (any(row.get(k)!=v for k,v in meta.items()) or row['model']!=model
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Mismatched response')
        yield decode(row)


if __name__=='__main__':
    if len(sys.argv)>1:
        runner = {'local':local,'groq':hosted}[sys.argv[1]]
        runner.main(jobs(),'26n',SCHEMA)
    else:
        for name, model in [('local','LFM3'),('groq',hosted.MODEL)]:
            votes = list(replay(HERE/f'26n-{name}.jsonl',model))
            print(name,votes)
            for label in LABELS:
                print(label,[v for v,r in zip(votes,cases()) if r[-1]==label])
