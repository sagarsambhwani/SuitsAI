import json
from pathlib import Path
import pytest

from benchmark.phase26r.run import job
from benchmark.phase26r.audit import totals
from benchmark.phase26s.run import HERE, manifest, pair, CHECK
from benchmark.phase26s.audit import audit


def test_only_prompt_changes():
    source = dict(policy='sample',regulation='table',parameter='test')
    for i in [1,2]:
        ordered = list(pair(i,source))
        assert ordered[0][0]['arm']==('baseline' if i==1 else 'check')
        (a,x),(b,y) = sorted(ordered,key=lambda p:p[0]['arm'])
        assert x==job(i,source)[1] and a['input']==job(i,source)[0]['input']
        assert a['input']!=b['input']
        assert y['messages'][0]['content']==x['messages'][0]['content']+'\n'+CHECK
        y['messages'][0]=x['messages'][0]
        assert y==x


def test_recount():
    data = json.loads((HERE/'results.json').read_bytes())
    assert set(data)=={'local','groq'}
    for arms in data.values():
        assert set(arms)=={'baseline','check'}
        for arm,group in arms.items():
            assert totals(group['cases'])==group['totals']
            for i,(row,ref) in enumerate(zip(group['cases'],manifest()['cases'],strict=True),1):
                assert (row['case'],row['arm'],row['expected'],row['parameter'])==(i,arm,ref[5],ref[4])
                assert row['input']==data['local'][arm]['cases'][i-1]['input']


def test_pdf_replay():
    files = [k+'.pdf' for k in manifest()['sources']]+['26s-local.jsonl','26s-groq.jsonl']
    if not all((Path('downloads')/f).exists() for f in files):
        pytest.skip('Original local archive unavailable')
    assert audit()==json.loads((HERE/'results.json').read_bytes())
