import json
from pathlib import Path
import pytest

from benchmark.phase26v.run import KEYS, BASE, ADD
from benchmark.phase26w.run import HERE, CHECK, jobs, manifest
from benchmark.phase26w.audit import assess, audit, recount, replay


def test_paired_inputs():
    batch = list(jobs())
    spec = manifest()
    assert len(batch)==20
    for i,(key,_,text,*_) in enumerate(spec['cases']):
        pair = batch[i*2:i*2+2]
        assert pair[0][0]['arm']==('constraint' if i%2 else 'baseline')
        (a,x),(b,y) = sorted(pair,key=lambda item:item[0]['arm'])
        assert a['input']!=b['input']
        assert x['messages'][0]['content']==BASE+'\n'+ADD
        assert y['messages'][0]['content']==BASE+'\n'+ADD+'\n'+CHECK
        y['messages'][0]=x['messages'][0]
        rule = spec['rules'][key]
        assert x==y and json.loads(x['messages'][1]['content'])==dict(
            parameter=rule[0],regulation=rule[1],policy=text)


def test_anchors():
    spec = manifest()
    for i,ref in enumerate(spec['cases'],1):
        rule = spec['rules'][ref[0]]
        obj = dict(zip(KEYS,rule[3]+ref[5],strict=True))
        obj.update(verdict=ref[3],rule_quote=rule[1],policy_quote=ref[2])
        row = dict(arm='structured',case=i,input='',done_reason='stop',raw=json.dumps(obj))
        r = assess(ref,rule,row)
        assert r['complete'] and r['rule_span'] and r['policy_span']


def test_reject_changed_prompt(tmp_path):
    path = tmp_path/'bad.jsonl'
    meta,_ = next(jobs())
    path.write_text(json.dumps(dict(meta,input='changed',model='LFM3')))
    with pytest.raises(ValueError,match='Input drift'):
        replay(path,'LFM3')


def test_archive_recount():
    data = json.loads((HERE/'results.json').read_bytes())
    assert set(data) in ({'local'}, {'local','groq'})
    for arms in data.values():
        assert set(arms)=={'baseline','constraint'}
        for arm,run in arms.items():
            assert recount(run['cases'])==run
            assert [r['input'] for r in run['cases']]==[m['input'] for m,_ in jobs() if m['arm']==arm]
            assert [r['expected'] for r in run['cases']]==[r[3] for r in manifest()['cases']]


def test_replay_archive():
    data = json.loads((HERE/'results.json').read_bytes())
    if not all(Path(f'downloads/26w-{name}.jsonl').exists() for name in data):
        pytest.skip('Original private output archive unavailable')
    assert audit(local_only='groq' not in data)==data

def test_reject_partial_archive(tmp_path):
    path = tmp_path/'partial.jsonl'
    path.write_bytes(b'')
    with pytest.raises(ValueError):
        replay(path,'LFM3')
