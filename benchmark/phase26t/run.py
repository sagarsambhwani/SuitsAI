"""Transfer the unchanged Phase 26S subject check to nonfinancial quantities."""
import json
from pathlib import Path
import sys
from benchmark.phase26s.run import CHECK
from benchmark.phase26r.run import SCHEMA, LABELS, sha, local, hosted

HERE = Path(__file__).parent
BASE = """Compare only the named parameter in the policy against the supplied rule.
Use aligned for matching terms on the same point, gap for an explicit contradiction,
and insufficient if the point is not established. Do not infer overall legal compliance.
Return JSON with verdict, rule_quote and policy_quote. Copy the relevant continuous
phrase from each input verbatim, including the operative wording or time limit.
For insufficient evidence quote what the policy does say."""


def manifest():
    raw = (HERE/'cases.json').read_text()
    if sha(raw.encode())!='dadef651d97b1d7e93b04fa68a83735adb6a73354b1966a73916e8600f2c8b13':
        raise ValueError('Reference drift')
    return json.loads(raw)


def jobs():
    spec = manifest()
    for i,(key,topic,_,text,*_) in enumerate(spec['cases'],1):
        source = dict(parameter=topic,regulation=spec['rules'][key][1],policy=text)
        for arm in (('baseline','check') if i%2 else ('check','baseline')):
            prompt = BASE if arm=='baseline' else BASE+'\n'+CHECK
            msgs = [dict(role='system',content=prompt),dict(role='user',content=json.dumps(source))]
            params = dict(messages=msgs,temperature=0,seed=26)
            yield dict(case=i,arm=arm,input=sha(json.dumps(params,sort_keys=True).encode())),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26t',SCHEMA)
