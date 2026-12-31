import json
import pytest

from benchmark.phase26l.audit import audit, assess, score, decode, HERE, norm, FIELDS
from benchmark.phase26l.task import cases, jobs


def test_complete_recount():
    assert audit(HERE)==json.loads((HERE/'results.json').read_bytes())


@pytest.mark.parametrize('bad',['0-3','3-1','1-5','2','1:2','1-1 2-2','text',None,False])
def test_bad_range(bad):
    assert decode('a b c','select',bad) is None


def test_oracle_roundtrip():
    for case in cases():
        source,*gold = case
        words = source.split()
        spans = {}
        for f,g in zip(FIELDS,gold,strict=True):
            if not g:
                spans[f] = ''
                continue
            match = [f'{i+1}-{j}' for i in range(len(words))
                     for j in range(i+1,len(words)+1)
                     if norm(' '.join(words[i:j]))==norm(g)]
            assert len(match)==1
            spans[f] = match[0]
        for arm,obj in [('copy',dict(zip(FIELDS,gold))),('select',spans)]:
            row = dict(raw=json.dumps(obj),arm=arm,case=1,done_reason='stop')
            assert assess(row,case)['exact']
            row['done_reason'] = 'length'
            assert not assess(row,case)['exact']


def test_no_label_or_id_in_user_content():
    for meta,params in jobs():
        source = cases()[meta['case']-1][0]
        payload = params['messages'][1]['content']
        if meta['arm']=='select':
            payload = ' '.join(s.split(':',1)[1] for s in payload.split())
        assert payload==source


def test_reject_partial_or_changed_input():
    rows = list(map(json.loads,(HERE/'26l-local.jsonl').read_bytes().splitlines()))
    with pytest.raises(ValueError):
        score(rows[:-1],'LFM3')
    with pytest.raises(ValueError):
        score(rows,'different')
    rows[1]['input'] = rows[0]['input']
    with pytest.raises(ValueError):
        score(rows,'LFM3')


def test_spurious_on_permission():
    row = dict(raw=json.dumps(dict.fromkeys(FIELDS,'1-2')),case=9,arm='select',done_reason='stop')
    result = assess(row,cases()[8])
    assert not result['exact'] and result['spurious']==list(FIELDS)
