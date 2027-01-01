import json
from pathlib import Path
import pytest

from benchmark.phase26v.run import HERE, KEYS, BASE, ADD, jobs, manifest, schema, SCHEMA
from benchmark.phase26v.audit import assess, scores, audit


def test_identical_evidence_without_reference_answers():
    spec = manifest()
    batch = list(jobs())
    assert len(batch)==20
    for i,(key,_,text,*_) in enumerate(spec['cases']):
        pair = batch[i*2:i*2+2]
        assert pair[0][0]['arm']==('structured' if i%2 else 'baseline')
        (a,x),(b,y) = sorted(pair,key=lambda item:item[0]['arm'])
        assert x['messages'][0]['content']==BASE
        assert y['messages'][0]['content']==BASE+'\n'+ADD
        assert schema(a)==SCHEMA and set(schema(b)['required'])==set(SCHEMA['required'])|set(KEYS)
        y['messages'][0]=x['messages'][0]
        rule = spec['rules'][key]
        assert x==y and json.loads(x['messages'][1]['content'])==dict(
            parameter=rule[0],regulation=rule[1],policy=text)


def test_field_anchors_and_verdict_independence():
    spec = manifest()
    for i,ref in enumerate(spec['cases'],1):
        rule = spec['rules'][ref[0]]
        obj = dict(zip(KEYS,rule[3]+ref[5],strict=True))
        obj.update(verdict='gap' if ref[3]!='gap' else 'aligned',rule_quote=rule[1],policy_quote=ref[2])
        row = dict(arm='structured',case=i,input='',done_reason='stop',raw=json.dumps(obj))
        result = assess(ref,rule,row)
        assert result['complete'] and result['rule_span'] and result['policy_span']
        assert scores([result])['complete_wrong']==[i]
        obj.update(verdict=ref[3],policy_actor='invented role')
        row['raw']=json.dumps(obj)
        assert scores([assess(ref,rule,row)])['incomplete_right']==[i]
        row['done_reason']='length'
        assert assess(ref,rule,row)['verdict']=='invalid'


def test_archive_recount():
    data = json.loads((HERE/'results.json').read_bytes())
    assert set(data)=={'local','groq'}
    for arms in data.values():
        assert set(arms)=={'baseline','structured'}
        for arm,run in arms.items():
            assert scores(run['cases'])==run['scores']
            assert [r['input'] for r in run['cases']]==[m['input'] for m,_ in jobs() if m['arm']==arm]
            assert [r['expected'] for r in run['cases']]==[r[3] for r in manifest()['cases']]


def test_replay_archive():
    if not all(Path(f'downloads/26v-{name}.jsonl').exists() for name in ('local','groq')):
        pytest.skip('Original private output archive unavailable')
    assert audit()==json.loads((HERE/'results.json').read_bytes())
