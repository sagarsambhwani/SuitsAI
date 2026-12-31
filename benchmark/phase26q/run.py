"""Run the unchanged 26P task followed by one isolated review."""
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys

from benchmark.phase26p.run import PROMPT, SCHEMA, hosted, local

HERE = Path(__file__).parent
REVIEW = """Recheck the original passage against your draft. Look for missed actions
by other actors and nested permissions. Check each actor, label, exception and exact
quote. Remove unsupported or duplicate entries. Preserve correct entries. Return the
entire corrected JSON object even if unchanged."""


def cases():
    data = (HERE/'cases.json').read_text()
    if hashlib.sha256(data.encode()).hexdigest()!='7d9666806648d3bbebaa98d03a605cfb41dc160e42134580eec93b43216c6e18':
        raise ValueError('Changed cases')
    return json.loads(data)


def jobs(drafts=None):
    for i,(_,text,_) in enumerate(cases(),1):
        messages = [dict(role='system',content=PROMPT),dict(role='user',content=text)]
        if drafts is not None:
            messages.extend([dict(role='assistant',content=drafts[i-1]['raw']),
                             dict(role='user',content=REVIEW)])
        params = dict(messages=messages,temperature=0,seed=26)
        digest = hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        yield dict(case=i,input=digest),params


def read(folder,name,drafts=None):
    phase = 'first' if drafts is None else 'review'
    model = hosted.MODEL if name=='groq' else 'LFM3'
    path = folder/f'26q-{phase}-{name}.jsonl'
    rows = list(map(json.loads,path.read_bytes().splitlines()))
    for (meta,_),row in zip(jobs(drafts),rows,strict=True):
        if (any(row.get(k)!=v for k,v in meta.items()) or row['model']!=model
                or not isinstance(row.get('raw'),str) or (name=='groq' and row.get('status')!=200)):
            raise ValueError('Mismatched response')
    return rows


if __name__=='__main__':
    name = sys.argv[1]
    runner = {'local':local,'groq':hosted}[name]
    if name=='groq' and not os.getenv('GROQ_API_KEY'):
        os.environ['GROQ_API_KEY'] = getpass.getpass('Groq access: ')
    runner.main(jobs(),'26q-first',SCHEMA)
    first = read(Path('downloads'),name)
    runner.main(jobs(first),'26q-review',SCHEMA)
    read(Path('downloads'),name,first)
