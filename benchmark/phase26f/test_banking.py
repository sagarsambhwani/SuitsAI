import json
import pytest

from benchmark.phase26f.audit import contains, result
from benchmark.phase26f.blind import load_review, reconcile
from benchmark.phase26f.run import HERE, read


@pytest.mark.parametrize('stage', ['page', 'unit', 'eligible', 'top3', 'first'])
def test_missing_evidence_cannot_win(stage):
    flags = dict.fromkeys(['page', 'unit', 'eligible', 'top3', 'first'], True)
    row = dict(finding=dict(status='insufficient'))
    assert result(row, flags, 'uncertain') == 'provisional_hit'
    assert result(row, flags, 'gap') == 'comparison'
    flags[stage] = False
    assert result(row, flags, 'uncertain') != 'provisional_hit'


def test_ingestion_error_and_normalization():
    assert result(dict(error='ValueError', stage='ingest'), {}, 'gap') == 'ingest_error'
    assert contains('NO  charges\nwill apply', ['no charges', 'will'])
    assert not contains('no charges', ['charges', 'activation'])
    assert not contains('anything', [])


def test_archive():
    rows = [json.loads(s) for s in (HERE/'responses.jsonl').read_bytes().splitlines()]
    refs = read('references.json')
    traces = read('results.json')
    assert len(set(r['id'] for r in rows)) == len(refs) == 10
    for row, ref, t in zip(rows, refs, traces, strict=True):
        assert row['id'] == ref[0] == t['id']
        assert t['expected'] == ref[5]
        assert t['first_loss'] == result(row, t, ref[5])
        assert t['actual'] == row.get('finding', {}).get('status')
        if row['stage'] == 'done':
            assert 1 <= len(row['hits']) <= 3


def test_review_identity_and_disagreement(tmp_path):
    source = read('sources.json')
    cases = [dict(policy=k, page=p, paragraph=n, sha256=source[k]['sha256'],
                  decision='uncertain', basis='synthetic test', policyPage=1)
             for k, p, n, *_ in read('references.json')]
    packet = dict(master=source['master']['sha256'], reviewer='A', cases=cases)
    path = tmp_path/'synthetic.json'

    def load():
        path.write_text(json.dumps(packet))
        return load_review(path)

    first = load()
    with pytest.raises(ValueError):
        reconcile(first, first)
    packet['reviewer'] = 'B'
    cases[0]['policyPage'] = 2
    assert reconcile(first, load())[cases[0]['policy']] == 'disputed'
    cases[0]['sha256'] = 'wrong'
    with pytest.raises(ValueError):
        load()
    cases[0]['sha256'] = source[cases[0]['policy']]['sha256']
    cases.pop()
    with pytest.raises(ValueError):
        load()
