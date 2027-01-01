"""Paired, allowlisted whole-document evaluation."""
from hashlib import sha256
from pathlib import Path
import json
import sys

from benchmark.phase27a.audit import pdf
from benchmark.phase26l import hosted, local
from benchmark.phase26w.oss import MODEL
from .document import prepare, SCHEMA

HERE = Path(__file__).parent


def panel():
    raw = (HERE/'cases.json').read_text()
    if sha256(raw.encode()).hexdigest()!='2a6ad60f2f5f966e852158723981f1ea92cc66d9aebe2de2241fdf02db659f7a':
        raise ValueError('Reference drift')
    spec = json.loads(raw)
    public = Path('downloads/ally.pdf').read_bytes()
    if sha256(public).hexdigest()!=spec['sha256']:
        raise ValueError('Changed public PDF')
    inputs = [(prepare('case.pdf',pdf(texts)),gold) for texts,gold in spec['cases']]
    return inputs+[(prepare('ally.pdf',public),None)]


def jobs(data):
    for i,((_,_,batch),_) in enumerate(data,1):
        for key,(_,params) in batch.items():
            yield dict(case=i,input=key),params


if __name__=='__main__':
    batch = list(jobs(panel()))
    print(len(batch),flush=True)
    if sys.argv[1]=='local':
        local.main(batch,'27d',SCHEMA,max_tokens=1024)
    elif sys.argv[1]=='groq':
        hosted.main(batch,'27d',SCHEMA,model=MODEL,effort='low',
                    record_invalid=True,max_completion_tokens=1024)
    elif sys.argv[1]=='gemini':
        from benchmark.phase27c.gemini import main
        main(batch=list(jobs(panel()[:1])),phase='27d')
