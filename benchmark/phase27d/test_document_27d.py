import json
from pathlib import Path

import pytest

from benchmark.phase27d import audit
from benchmark.phase27d.document import reconcile, prepare, report
from benchmark.phase27d.run import HERE, pdf


def span(page,start,text):
    return dict(page=page,start=start,end=start+len(text),text=text)


def test_qualified_and_unqualified_never_silently_merge():
    action = span(1,8,'release funds')
    first = dict(action=action)
    qualified = dict(first,exception=span(2,0,'unless disputed'))
    sites = reconcile([('left',first),('both',qualified),('repeat',first)])
    assert len(sites)==1 and sites[0]['disagreement']
    a,b = sites[0]['variants']
    assert a['windows']==['left','repeat']
    assert 'exception' not in a['fields']
    assert b['fields']==qualified


def test_overlapping_and_repeated_actions():
    entries = [(str(i),dict(action=a)) for i,a in enumerate([
        span(1,0,'must close account'),span(1,5,'close account'),
        span(1,30,'close account'),span(2,5,'close account')])]
    sites = reconcile(entries)
    assert [s['overlaps'] for s in sites]==[[1],[0],[],[]]
    assert [s['disagreement'] for s in sites]==[True,True,False,False]


def test_invalid_and_missing_are_not_coverage():
    doc = prepare('case.pdf',pdf(['Please file.','Please read.']))
    keys = list(doc[2])
    rows = {k:dict(input=k,raw='{"duties":[]}',done_reason='stop') for k in keys}
    assert report(doc,rows)['covered_pages']==2
    rows[keys[1]]['done_reason']='length'
    del rows[keys[2]]
    partial = report(doc,rows)
    assert partial['invalid']==keys[1:]
    assert partial['covered_pages']==1 and partial['unseen_by_page'][1]>0
    rows[keys[0]]['input']='changed'
    with pytest.raises(ValueError):
        report(doc,rows)


def test_no_credit_for_merged_or_wrong_page_actions():
    doc = prepare('case.pdf',pdf(['File reports and notify staff.']))
    key = next(iter(doc[2]))
    item = dict(action='File reports and notify staff',actor='',condition='',deadline='',exception='')
    row = dict(input=key,done_reason='stop',raw=json.dumps(dict(duties=[item])))
    result = report(doc,{key:row})
    gold = [[1,'','file reports','','',''],[1,'','notify staff','','','']]
    assert audit.score(result,gold)['found']==0
    assert audit.score(result,[[2,'','file reports','','','']])['found']==0


def test_frozen_results():
    data = json.loads((HERE/'results.json').read_bytes())
    for name,run in data.items():
        assert run['requests']==sum(d['full']['windows'] for d in run['documents'])
        for doc in run['documents']:
            assert doc['full']['skipped']==0
            assert doc['full']['unseen']<=doc['preview']['unseen']
        for arm,total in run['labelled'].items():
            assert total['unambiguous']<=total['complete']<=total['found']
            assert total['found']+total['missed']==total['expected']
            assert total['expected']==(1 if name=='gemini' else 7)


def test_original_replay():
    data = json.loads((HERE/'results.json').read_bytes())
    if not all(Path(f'downloads/27d-{n}.jsonl').exists() for n in data):
        pytest.skip('Run archives unavailable')
    assert audit.audit(data)==data
