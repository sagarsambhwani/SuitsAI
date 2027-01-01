"""Compare two decision instructions with identical evidence fields."""
import json
from pathlib import Path
import sys
from benchmark.phase26v.run import BASE, ADD, STRUCTURED, hosted, local, sha

HERE = Path(__file__).parent
PRIOR = BASE+'\n'+ADD
CHECK = """Return gap only when the policy affirmatively commits to incompatible
terms for the same responsible party, action and trigger as the rule.
If a necessary link or commitment is missing, return insufficient."""


def manifest():
    data = (HERE/'cases.json').read_text()
    if sha(data.encode())!='46a7fd3cd47b0bb02c93cede62c46d90b319a4574d8cebb12f0294a27cac743f':
        raise ValueError('Reference drift')
    return json.loads(data)


def jobs():
    spec = manifest()
    for i,(key,_,text,*_) in enumerate(spec['cases'],1):
        topic,rule,*_ = spec['rules'][key]
        src = dict(parameter=topic,regulation=rule,policy=text)
        for arm in (('baseline','constraint') if i%2 else ('constraint','baseline')):
            prompt = PRIOR if arm=='baseline' else PRIOR+'\n'+CHECK
            msgs = [dict(role='system',content=prompt),dict(role='user',content=json.dumps(src))]
            params = dict(messages=msgs,temperature=0,seed=26)
            digest = sha(json.dumps([params,STRUCTURED],sort_keys=True).encode())
            yield dict(case=i,arm=arm,input=digest),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26w',STRUCTURED)
