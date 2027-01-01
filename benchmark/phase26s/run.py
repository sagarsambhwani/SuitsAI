"""Paired prompt comparison with the same frozen rule and citation format."""
import json
from pathlib import Path
import sys
from benchmark.phase26r.run import SCHEMA, sha, job, passages, hosted, local

HERE = Path(__file__).parent
CHECK = """First identify what event the policy amount governs. Compare that subject to
the named parameter before comparing numbers. If the subjects differ or the link is
unclear, return insufficient even if the amounts match or differ."""


def manifest():
    raw = (HERE/'cases.json').read_text()
    if sha(raw.encode())!='466dcce76d517ec9c799ac47868075c24d40dc460c5192a88dedc69380152b25':
        raise ValueError('Reference drift')
    return json.loads(raw)


def pair(i,source):
    for arm in (('baseline','check') if i%2 else ('check','baseline')):
        meta,params = job(i,source)
        if arm=='check':
            params['messages'][0]['content'] += '\n'+CHECK
            meta['input'] = sha(json.dumps(params,sort_keys=True).encode())
        yield dict(meta,arm=arm),params


def jobs():
    for i,src in enumerate(passages(spec=manifest()),1):
        yield from pair(i,src)


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main(jobs(),'26s',SCHEMA)
