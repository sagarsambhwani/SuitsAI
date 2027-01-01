"""Paired single-call comparison with explicit evidence fields."""
import json
from pathlib import Path
import sys
from benchmark.phase26u.run import PRIOR, EXTRA, SCHEMA, hosted, local, sha

HERE = Path(__file__).parent
BASE = PRIOR+'\n'+EXTRA
ROLES = ('actor','action','deadline')
KEYS = [side+'_'+role for side in ('rule','policy') for role in ROLES]
PROPERTIES = {**{k:dict(type='string') for k in KEYS}, **SCHEMA['properties']}
STRUCTURED = dict(type='object',properties=PROPERTIES,required=list(PROPERTIES),
                  additionalProperties=False)
ADD = """In that same JSON, first provide rule_actor, rule_action, rule_deadline,
policy_actor, policy_action, policy_deadline. Copy each verbatim from its side as
one short continuous phrase. Choose the party performing the timed action, its
verb with object, and the time limit for that action. Use an empty string for
missing information. Then include verdict, rule_quote and policy_quote as requested."""


def schema(meta):
    return {'baseline':SCHEMA,'structured':STRUCTURED}[meta['arm']]


def manifest():
    data = (HERE/'cases.json').read_text()
    if sha(data.encode())!='76886e27946a2ec872cb96b9d1c4969e89dcab8d870e76e19684df8d477fd0a0':
        raise ValueError('Reference drift')
    return json.loads(data)


def jobs():
    spec = manifest()
    for i,(key,_,text,*_) in enumerate(spec['cases'],1):
        topic,rule,*_ = spec['rules'][key]
        src = dict(parameter=topic,regulation=rule,policy=text)
        for arm in (('baseline','structured') if i%2 else ('structured','baseline')):
            prompt = BASE if arm=='baseline' else BASE+'\n'+ADD
            msgs = [dict(role='system',content=prompt),dict(role='user',content=json.dumps(src))]
            params = dict(messages=msgs,temperature=0,seed=26)
            meta = dict(case=i,arm=arm)
            digest = sha(json.dumps([params,schema(meta)],sort_keys=True).encode())
            yield dict(meta,input=digest),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26v',schema)
