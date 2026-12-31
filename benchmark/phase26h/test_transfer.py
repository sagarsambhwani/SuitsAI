from copy import deepcopy
import json
import pytest

from benchmark.phase26h.run import HERE, read, variant, windows, search
from benchmark.phase26h.audit import audit
from services.review.preservation import EvidencePage


def rows():
    return [json.loads(s) for s in (HERE/'responses.jsonl').read_bytes().splitlines()]


def test_archive():
    assert audit(rows()) == read('results.json')
    assert len({x['sha256'] for x in read('sources.json').values()}) == 5
    hashes = {k:v['sha256'] for k,v in read('sources.json').items()}
    assert {'26h-'+k:v for k,v in hashes.items()} == read('../exposure/phase26h.json')['sources']


@pytest.mark.parametrize('change', ['missing','substitute','reorder','relabel','duplicate'])
def test_drift(change):
    values = rows()
    if change == 'missing':
        values.pop()
    elif change == 'substitute':
        values[0]['passage']['page'] += 1
    elif change == 'reorder':
        values.reverse()
    elif change == 'relabel':
        values[0]['kind'] = 'extend'
    else:
        values.append(deepcopy(values[-1]))
    with pytest.raises(ValueError):
        audit(values)


def test_controls():
    original = tuple(EvidencePage(n, t, 'pypdf', 'original', {})
                     for n,t in enumerate(['scope', 'conditions', 'reply within 21 days'],1))
    edited = variant(original, 'extend')
    omitted = variant(original, 'omit')
    assert len(windows(edited)) == 3 and len(windows(omitted)) == 2
    assert '30 days' in edited[-1].text and '21 days' in original[-1].text
    assert len({p[0].digest for p in (original,edited,omitted)}) == 3
    assert not search('reply', windows(omitted))
    with pytest.raises(ValueError):
        variant(edited, 'extend')


def test_diagnostic_never_replaces_first():
    values = rows()
    before = audit(values)
    diag = next(r for r in values if r['arm']=='diagnostic')
    diag['opinion']['relation']='conflict'
    after = audit(values)
    assert before['details'] == after['details']
    assert before['metrics']['raw']['correct'] == after['metrics']['raw']['correct']


def test_error_is_not_abstention():
    values = rows()
    values[-1]['error']='timeout'
    result = audit(values)['metrics']
    for name in ['raw','review']:
        assert result[name]['unscored'] == 1 and result[name]['negative_abstentions'] == 3
