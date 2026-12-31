import pytest

from benchmark.phase26o.run import cases, jobs, HERE, hosted
from benchmark.phase26o.audit import assess, decode, replay, contains


def test_frozen_inputs_without_hints():
    assert len(cases())==10
    for (_,text,gold),(_,params) in zip(cases(),jobs(),strict=True):
        assert params['messages'][1]==dict(role='user',content=text)
        actions = [dict(quote=k,label=v) for k,v in gold.items()]
        assert assess(text,gold,actions)['exact']


def test_invalid_is_not_empty():
    for raw in ['null','{}','{"actions":[{}]}']:
        assert decode(dict(done_reason='stop',raw=raw)) is None
    assert assess('definition',{},[])['exact']
    assert not assess('definition',{},None)['exact']
    assert not contains('bookkeeper','keep')


@pytest.mark.parametrize('phrase,reason',[
    ('invent','absent_quote'),('may','unanchored'),('send and may keep','ambiguous')])
def test_unmatched(phrase,reason):
    result = assess('must send and may keep',{'send':'required','keep':'permitted'},
                    [dict(quote=phrase,label='required')])
    assert result[reason]==result['missing_duty']==result['unsupported_required']==1


def test_duplicate_cannot_repair_label():
    got = assess('must send',{'send':'required'},
                 [dict(quote='send',label=k) for k in ['permitted','required']])
    assert got['duplicate']==got['misclassified_duty']==1
    assert not got['correct'] and not got['exact']


def test_archives():
    for name,model in [('local','LFM3'),('groq',hosted.MODEL)]:
        rows = list(replay(HERE/f'26o-{name}.jsonl',model))
        assert len(rows)==10
        for _,counts in rows:
            assert counts['correct']<=counts['found']<=counts['references']
