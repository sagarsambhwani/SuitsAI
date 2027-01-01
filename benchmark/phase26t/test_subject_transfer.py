import json
from pathlib import Path
import pytest

from benchmark.phase26s.run import CHECK
from benchmark.phase26t.run import HERE, BASE, jobs, manifest
from benchmark.phase26t.audit import assess, summarize, audit


def test_only_difference_is_frozen_instruction():
    requests = iter(jobs())
    refs = manifest()
    for i,(key,topic,_,text,*_) in enumerate(refs['cases'],1):
        ordered = [next(requests),next(requests)]
        assert ordered[0][0]['arm']==('baseline' if i%2 else 'check')
        (a,x),(b,y) = sorted(ordered,key=lambda pair:pair[0]['arm'])
        assert a['case']==b['case']==i
        assert x['messages'][0]['content']==BASE
        assert y['messages'][0]['content']==BASE+'\n'+CHECK
        y['messages'][0]=x['messages'][0]
        assert x==y
        assert json.loads(x['messages'][1]['content'])==dict(
            parameter=topic,regulation=refs['rules'][key][1],policy=text)
    assert not list(requests)


def test_quotes_independent_of_verdict():
    refs = manifest()
    for ref in refs['cases']:
        rule = refs['rules'][ref[0]]
        obj = dict(verdict=ref[4],rule_quote=rule[1],policy_quote=ref[3])
        row = dict(case=1,input='',done_reason='stop',raw=json.dumps(obj))
        hit = assess(ref,rule,row)
        assert hit['rule_span'] and hit['policy_span']
        obj['policy_quote']='invented text '+ref[5]
        row['raw']=json.dumps(obj)
        assert not assess(ref,rule,row)['policy_span']
        row['done_reason']='length'
        assert assess(ref,rule,row)['verdict']=='invalid'


def test_recount():
    data = json.loads((HERE/'results.json').read_bytes())
    assert set(data)=={'local','groq'}
    for arms in data.values():
        assert set(arms)=={'baseline','check'}
        for arm,run in arms.items():
            assert summarize(run['cases'])==run['scores']
            assert [r['input'] for r in run['cases']]==[m['input'] for m,_ in jobs() if m['arm']==arm]


def test_original_replay():
    if not all(Path(f'downloads/26t-{n}.jsonl').exists() for n in ['local','groq']):
        pytest.skip('Original model archives unavailable')
    assert audit()==json.loads((HERE/'results.json').read_bytes())
