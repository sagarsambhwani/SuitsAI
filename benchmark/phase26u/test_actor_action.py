import json
from pathlib import Path
import pytest

from benchmark.phase26t.run import BASE, CHECK
from benchmark.phase26u.run import HERE, EXTRA, jobs, manifest
from benchmark.phase26u.audit import paired, score, audit, replay


def test_prior_prompt_and_no_hints():
    spec = manifest()
    batch = list(jobs())
    assert len(batch)==2*len(spec['cases'])==20
    for i,(key,topic,_,policy,*_) in enumerate(spec['cases']):
        two = batch[2*i:2*i+2]
        assert two[0][0]['arm']==('baseline' if i%2==0 else 'check')
        (a,x),(b,y) = sorted(two,key=lambda item:item[0]['arm'])
        assert x['messages'][0]['content']==BASE+'\n'+CHECK
        assert y['messages'][0]['content']==x['messages'][0]['content']+'\n'+EXTRA
        assert a['input']!=b['input']
        y['messages'][0]=x['messages'][0]
        assert x==y and json.loads(x['messages'][1]['content'])==dict(
            parameter=topic,policy=policy,regulation=spec['rules'][key][1])


def test_false_alignment_is_not_a_missed_gap():
    row = dict(case=1,bank='sample',expected='insufficient',verdict='aligned',
               rule_span=True,policy_span=True)
    counts = score([row])
    assert counts['false_matches_on_unknown']==1
    assert counts['all']['missed_gap']==counts['all']['supported']==0
    with pytest.raises(ValueError):
        paired(dict(baseline=[row],check=[dict(row,case=2)]))


def test_recount():
    data = json.loads((HERE/'results.json').read_bytes())
    assert set(data)=={'local','groq'}
    for run in data.values():
        assert paired(run['cases'])==run['pairs']
        for arm,rows in run['cases'].items():
            assert score(rows)==run['scores'][arm]
            assert [r['input'] for r in rows]==[m['input'] for m,_ in jobs() if m['arm']==arm]
            assert [r['expected'] for r in rows]==[c[4] for c in manifest()['cases']]


def test_reject_incomplete_archive(tmp_path):
    path = tmp_path/'partial.jsonl'
    path.write_bytes(b'')
    with pytest.raises(ValueError):
        replay(path,'LFM3')


def test_run_archive():
    if not all(Path(f'downloads/26u-{n}.jsonl').exists() for n in ('local','groq')):
        pytest.skip('Original run archive unavailable')
    assert audit()==json.loads((HERE/'results.json').read_bytes())
