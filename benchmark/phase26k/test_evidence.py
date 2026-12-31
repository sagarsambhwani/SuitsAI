import json
import pytest

from benchmark.phase26k.verify import verify, locate, Side
from benchmark.phase26k.diagnostic import references


@pytest.mark.parametrize('a,b,label,ref', list(references()))
def test_reference_spans(a,b,label,ref):
    for source,key in [(a,'rule'),(b,'policy')]:
        item = Side(**ref[key])
        spans = locate(source,item)
        for field,text in ref[key].items():
            if text:
                assert source[slice(*spans[field])] == text
    result = verify(a,b,json.dumps(dict(ref,relation=label)))[1]
    if 'Clients may' in b:
        assert result=='unknown'
    else:
        assert result==label


@pytest.mark.parametrize('field,value', [
    ('actor','unquoted'),('actor',''),('deadline','6 days'),
    ('action','release'),('mandate','must release'),('action','funds'),
    ('trigger','funds'),('exception','funds')])
def test_wrong_span(field,value):
    a,b,label,ref = list(references())[12]
    ref['rule'][field] = value
    assert verify(a,b,json.dumps(dict(ref,relation=label)))[1]=='unknown'


@pytest.mark.parametrize('idx',[3,5,6,7,8,10])
def test_false_alignment(idx):
    a,b,_,ref = list(references())[idx]
    ref.update(same_obligation=True,relation='conflict' if idx in (3,5,7) else 'consistent')
    assert verify(a,b,json.dumps(ref))[1]=='unknown'


def test_duplicate_and_invalid():
    a,b,label,ref = list(references())[12]
    raw = json.dumps(dict(ref,relation=label))
    assert verify(a+a,b,raw)[1]=='unknown'
    assert verify(a,b,'{}')[1]=='unknown'
    assert verify(a,b,raw.replace('true','1'))[1]=='unknown'
    assert verify(a,b,raw.replace('conflict','consistent'))[1]=='unknown'


def test_recount():
    from benchmark.phase26k.score import summarize, HERE, digest, trace
    rows = json.loads((HERE/'traces.json').read_bytes())
    assert summarize(rows)==json.loads((HERE/'results.json').read_bytes())
    assert len({(r['group'],r['key']) for r in rows})==len(rows)==47
    probes = json.loads((HERE.parent/'phase26j/probes.json').read_bytes())
    cases = json.loads((HERE/'cases.json').read_bytes())
    inputs = {('probe',k):(a,b,g) for k,a,b,g in probes}
    inputs.update({('new',str(i)):tuple(r) for i,r in enumerate(cases,1)})
    for row in rows:
        if row['group'] in ('probe','new'):
            a,b,gold = inputs.pop((row['group'],row['key']))
            assert row['request']==digest(a,b) and row['gold']==gold
            raw = row['response'] if row['finish']=='stop' else ''
            assert verify(a,b,raw)==tuple(row[k] for k in ('vote','candidate','reason','spans'))
            assert trace(a,b).decide(row['vote'],'baseline')[0]==row['baseline']
    assert not inputs


@pytest.mark.xfail(strict=True, reason="Model can incorrectly align approve and acknowledge")
def test_wrong_action_even_when_model_asserts_alignment():
    a,b,_,ref = list(references())[4]
    ref.update(same_obligation=True, relation='conflict')
    assert verify(a,b,json.dumps(ref))[1]=='unknown'
