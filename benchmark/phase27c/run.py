"""Hosted runners only see the pinned public and synthetic panel."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmark.phase27a.audit import pdf
from benchmark.phase26l import hosted, local
from benchmark.phase26w.oss import MODEL
from .pipeline import plan, SCHEMA

HERE = Path(__file__).parent
ANZ = Path('downloads/anz.pdf')


def panel():
    raw = (HERE/'cases.json').read_text()
    if sha256(raw.encode()).hexdigest()!='02b54abe996967778e43f8ba517d7a55aed135becbb5feba3a2651448f5f0ac8':
        raise ValueError('Reference drift')
    spec = json.loads(raw)
    items = [(pdf(pages),gold) for pages,gold in spec['cases']]
    original = ANZ.read_bytes()
    if sha256(original).hexdigest()!=spec['anz_sha256']:
        raise ValueError('Changed ANZ PDF')
    items.append((original,None))
    return [(plan('panel.pdf',raw),gold) for raw,gold in items]


def jobs(data,subset=False):
    for i,((_,_,batch),_) in enumerate(data,1):
        if subset and i>2:
            break
        for key,(_,params) in batch.items():
            yield dict(case=i,input=key),params


if __name__=='__main__':
    data = panel()
    batch = list(jobs(data))
    if sys.argv[1]=='local':
        local.main(batch,'27c',SCHEMA,max_tokens=1024)
    elif sys.argv[1]=='groq':
        hosted.main(batch,'27c',SCHEMA,model=MODEL,effort='low',
                    record_invalid=True,max_completion_tokens=1024)
    else:
        print(len(batch),[len(item[0][2]) for item in data])
