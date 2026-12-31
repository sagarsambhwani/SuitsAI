"""Send only the public text to the existing paired runners."""
import hashlib
import json
from pathlib import Path
import sys

from benchmark.phase26l import hosted, local

HERE = Path(__file__).parent
LABELS = ['required', 'permitted', 'prohibited', 'unclear']
ITEM = dict(type='object', properties=dict(quote=dict(type='string'),
            label=dict(type='string', enum=LABELS)), required=['quote','label'],
            additionalProperties=False)
SCHEMA = dict(type='object', properties=dict(actions=dict(type='array', items=ITEM)),
              required=['actions'], additionalProperties=False)
PROMPT = """Discover each distinct action explicitly required, permitted or prohibited
by this passage, including passive wording and nested options. Ignore definitions,
incidental events and hypothetical actions. Use unclear only for uncertain modality.
Return JSON with an actions array. For each action include a quote copied verbatim
as one continuous phrase containing the verb and its object or complement, and
a label (required, permitted, prohibited or unclear). Keep each quote specific
to one action. If no such actions exist, return an empty array."""


def cases():
    data = (HERE/'cases.json').read_text()
    if hashlib.sha256(data.encode()).hexdigest()!='76a5de24594817ba99ce746b4e39a1eae6c6604b8a1751b773ebba451e75ba52':
        raise ValueError('Changed cases')
    return json.loads(data)


def jobs():
    for i,(_,text,_) in enumerate(cases(),1):
        messages = [dict(role='system',content=PROMPT),dict(role='user',content=text)]
        params = dict(messages=messages,temperature=0,seed=26)
        digest = hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        yield dict(case=i,input=digest),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26o',SCHEMA)
