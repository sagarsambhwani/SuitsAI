"""Paired actor/action instruction. No extra inference step."""
import json
from pathlib import Path
import sys

from benchmark.phase26t.run import BASE, CHECK, SCHEMA, hosted, local, sha

HERE = Path(__file__).parent
PRIOR = BASE+'\n'+CHECK
EXTRA = """For each text independently identify who acts, what they do, to whom,
and what triggers that action. Compare those roles and actions before the terms.
Equivalent wording counts. A different actor or action leaves the target unproven
unless the passage also addresses that target. Keep the requested JSON format."""


def manifest():
    raw = (HERE/'cases.json').read_text()
    if sha(raw.encode())!='afc3977ef7fbdeae3d9caec11887330407e3e518ee244b46723c49a62280d7bd':
        raise ValueError('Changed reference')
    return json.loads(raw)


def jobs():
    spec = manifest()
    for i,(key,topic,_,text,*_) in enumerate(spec['cases'],1):
        source = dict(parameter=topic,regulation=spec['rules'][key][1],policy=text)
        for arm in (('baseline','check') if i%2 else ('check','baseline')):
            prompt = PRIOR if arm=='baseline' else PRIOR+'\n'+EXTRA
            msgs = [dict(role='system',content=prompt),dict(role='user',content=json.dumps(source))]
            params = dict(messages=msgs,temperature=0,seed=26)
            yield dict(case=i,arm=arm,input=sha(json.dumps(params,sort_keys=True).encode())),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26u',SCHEMA)
