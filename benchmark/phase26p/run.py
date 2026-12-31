"""Send only the public text to the existing paired runners."""
import hashlib
import json
from pathlib import Path
import sys

from benchmark.phase26l import hosted, local

HERE = Path(__file__).parent
LABELS = ['required', 'permitted', 'prohibited', 'unclear']
ITEM = dict(type='object', properties=dict(actor=dict(type='string'),quote=dict(type='string'),
            label=dict(type='string', enum=LABELS),exception=dict(type='string')),
            required=['actor','quote','label','exception'], additionalProperties=False)
SCHEMA = dict(type='object', properties=dict(actions=dict(type='array', items=ITEM)),
              required=['actions'], additionalProperties=False)
PROMPT = """Discover every distinct required, permitted or prohibited action in this passage.
Include nested options and alternatives. Keep coordinated verbs sharing a modal and
object together. Ignore incidental events and definitions. Return JSON with an actions array.
For each action copy three separate continuous verbatim spans:
actor (grammatical subject, including a document or pronoun),
quote (one action only, verb and object or complement),
exception (explicit except or unless clause applying to that action only, otherwise "").
Do not treat ordinary conditions as exceptions. Use label required, permitted,
prohibited or unclear for uncertain modality. Use an empty array if none."""


def cases():
    data = (HERE/'cases.json').read_text()
    if hashlib.sha256(data.encode()).hexdigest()!='d6266abfd0a511b1f954ad6a0b2dd1677df8b96bb9e0a32cc2531afecb896097':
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
    runner.main(jobs(),'26p',SCHEMA)
