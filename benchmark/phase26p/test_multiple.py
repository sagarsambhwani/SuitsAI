import json
from benchmark.phase26p.audit import assess, decode, results
from benchmark.phase26p.run import HERE, cases, jobs


def test_reference_and_no_hints():
    for (_,text,refs),(_,params) in zip(cases(),jobs(),strict=True):
        assert params['messages'][1]==dict(role='user',content=text)
        predictions = [dict(quote=q,actor=a,label=l,exception=e[0] if e else '')
                       for q,l,a,*e in refs]
        assert assess(text,refs,predictions)[0]['exact']


def test_wrong_party_and_exception():
    _,text,refs = cases()[-1]
    q,l,a,e = refs[0]
    bad = dict(quote=q,actor='borrower',label=l,exception='')
    other = dict(quote=refs[1][0],actor=a,label=refs[1][1],exception=e)
    counts,_ = assess(text,refs,[bad,other])
    assert counts['found']==2 and counts['actor']==1
    assert not counts['complete'] and not counts['exception']


def test_duplicates_and_unverified_claims():
    _,text,refs = cases()[0]
    item = dict(quote=refs[0][0],label='required',actor='institution',exception='')
    counts,_ = assess(text,refs,[item,item,dict(item,quote=text),dict(item,quote='invented')])
    assert counts['duplicate']==counts['merged']==counts['absent']==counts['missed_duty']==1
    assert counts['extra_required']==3 and not counts['exact']


def test_invalid_and_replay():
    assert decode(dict(raw='{"actions":[]}',done_reason='length')) is None
    assert decode(dict(raw='{"actions":[{}]}',done_reason='stop')) is None
    assert results()==json.loads((HERE/'results.json').read_bytes())
