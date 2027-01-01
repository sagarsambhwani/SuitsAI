"""Only this pinned fixture set may use hosted models."""
from hashlib import sha256
from pathlib import Path
import json
import sys
from benchmark.phase27a.audit import pdf
from benchmark.phase26l import local, hosted
from benchmark.phase26w.oss import MODEL
from benchmark.phase27c import gemini
from .engine import plan, jobs, schema, evaluate

HERE = Path(__file__).parent
MODELS = dict(local='LFM3',groq=MODEL,gemini=gemini.MODEL)


def panel(provider):
    raw = (HERE/'cases.json').read_text()
    if sha256(raw.encode()).hexdigest()!='4af835250125c4325e28db5c67fca74bf37b416dadcb647b37d4a9637889da56':
        raise ValueError('Reference drift')
    cases = json.loads(raw)
    if provider=='gemini':
        cases = cases[:1]
    return [(case,plan(pdf(case['rule']),pdf(case['policy']))) for case in cases]


def batch(data):
    return [job for i,(_,pair) in enumerate(data,1) for job in jobs(pair,i)]


def run(provider):
    requests = batch(panel(provider))
    print(len(requests),flush=True)
    if provider=='local':
        local.main(requests,'28',schema,max_tokens=1024)
    elif provider=='groq':
        hosted.main(requests,'28',schema,model=MODEL,effort='low',record_invalid=True,max_completion_tokens=1024)
    elif provider=='gemini':
        gemini.main(batch=requests,phase='28',schema=schema)


def replay(provider):
    data = panel(provider)
    lines = Path('downloads',f'28-{provider}.jsonl').read_bytes().splitlines()
    rows = {}
    for line,(meta,_) in zip(lines,batch(data),strict=True):
        row = json.loads(line)
        if (any(row.get(k)!=v for k,v in meta.items()) or row.get('model')!=MODELS[provider]
                or row.get('status',200)!=200):
            raise ValueError('Archive mismatch')
        rows[meta['input']] = row
    return [(case,evaluate(pair,rows)) for case,pair in data]


if __name__=='__main__':
    run(sys.argv[1])
