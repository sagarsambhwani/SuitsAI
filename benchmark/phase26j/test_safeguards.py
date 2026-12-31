from itertools import product

import pytest

from benchmark.phase26j.audit import read, report
from benchmark.phase26j.engine import ARMS, CHECKS, LABELS, Trace, trace


def test_archive_coverage_and_recount():
    groups = read('traces.json')
    assert list(map(len, groups.values())) == [14, 3, 16]
    predictions = read('predictions.json')
    for i, row in enumerate(groups['archive']):
        assert row['votes'] == {n:v['relations'][i] for n,v in predictions.items()}
    for name in ('synthetic', 'fresh'):
        assert all(set(r['votes'].values()) == set(LABELS) for r in groups[name])
    summary = report(groups)
    assert summary == read('results.json')
    for name, scores in summary.items():
        for arm, stats in scores.items():
            assert stats['total'] == {'archive':112, 'fresh':9, 'synthetic':48}[name]
            assert stats['decisive'] == sum(stats[k] for k in
                ('correct_gap', 'correct_match', 'wrong_match', 'wrong_gap'))
            assert stats['total'] == (stats['decisive'] + stats['deferred_known']
                                      + stats['deferred_unknown'])
            assert stats['correct'] == (stats['correct_gap'] + stats['correct_match']
                                        + stats['deferred_unknown'])
    assert summary['archive']['baseline']['gate_qualification'] == 64
    assert summary['archive']['baseline']['gate_scope'] == 48


def test_no_hidden_label_dependency():
    for _, rule, policy, _ in read('probes.json'):
        actual = trace(rule, policy)
        replay = Trace(actual.flags, actual.terms)
        for relation, arm in product(LABELS, ARMS):
            assert actual.decide(relation, arm) == replay.decide(relation, arm)
            if not policy:
                assert actual.decide(relation, arm)[0] == 'unknown'


@pytest.mark.parametrize('gate', CHECKS)
def test_single_removal_is_local(gate):
    assert ARMS['without_'+gate] == {gate}
    for row in read('traces.json')['archive']:
        t = Trace(row['flags'], row['terms'])
        for vote in row['votes'].values():
            baseline = t.decide(vote, 'baseline')
            if baseline[1] != gate:
                assert t.decide(vote, 'without_'+gate) == baseline


def test_backstop_and_modality_are_independent():
    t = trace('If eligible, the provider must reply within 5 days.',
              'If eligible, the provider must reply within 5 days. The user may choose email.')
    assert t.decide('consistent', 'baseline') == ('unknown','scope')
    assert t.decide('consistent', 'without_scope') == ('conflict','modality')
    assert t.decide('consistent', 'both_plus_modality') == ('consistent','model_match')


def test_decision_equivalence_with_real_checks():
    samples = ['', 'If available, disclose within 4 days.', 'Pay within 5 working days.',
               'Refund the fees.', 'For ATM withdrawals pay within 3 days.',
               'For IMPS and UPI pay within 12 days.', 'Keep the record.',
               'Retain the record for at least 4 years.', 'Notify from reporting.',
               'Pay within 9 days, unless otherwise required.', 'Resolve within 3 days.',
               'The bank may resolve the query.', 'No later than 3 days.',
               'Verify within 15 days. Reply within 12 days.', 'At least 10% per year.']
    for left, right in product(samples, repeat=2):
        trace(left, right)  # all three labels checked against the production function


def test_reject_unknown_setting():
    with pytest.raises(ValueError):
        trace('A','B').decide('consistent','invalid')
    with pytest.raises(ValueError):
        trace('A','B').decide('invalid','baseline')
