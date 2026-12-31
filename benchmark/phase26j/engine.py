"""Offline counterfactuals only. Never patch the running application."""
from dataclasses import dataclass
import re
from types import SimpleNamespace

from services.review.compare import clean, conflicts, limits, SCOPE, MANDATE, WEAK
from services.review.scope import describe
from services.review.workflow import evaluate
from services.review.models import LegacyOpinion

LABELS = ('consistent', 'conflict', 'unknown')
STATUS = {'bounds_consistent': 'consistent', 'possible_gap': 'conflict',
          'insufficient': 'unknown'}
EARLY = ('multiple_events', 'event', 'qualification', 'trigger', 'action', 'subject')
CHECKS = EARLY + ('scope', 'modality', 'numeric', 'multiple_bounds', 'model_conflict',
                  'comparable_bounds')
PAIR = frozenset(('qualification', 'scope'))
ARMS = {'baseline': frozenset(), **{'without_'+k: frozenset([k]) for k in CHECKS},
        'without_both': PAIR,
        **{'both_plus_'+k: PAIR | {k} for k in ('modality', 'numeric', 'comparable_bounds')},
        'without_scope_and_early': PAIR.union(EARLY), 'raw': frozenset(CHECKS)}


def subjects(text):
    return set(re.findall(r'[a-z]{3,}', clean(text))) - {
        'the', 'bank', 'must', 'shall', 'within', 'days', 'day', 'working', 'hours',
        'calendar', 'business', 'months', 'years', 'least', 'most', 'per', 'inr',
    }


@dataclass(frozen=True)
class Trace:
    flags: dict
    terms: dict

    def decide(self, relation, arm):
        if relation not in LABELS or arm not in ARMS:
            raise ValueError('Unexpected input')
        if self.flags['empty']:
            return 'unknown', 'empty'
        if arm == 'raw':
            return relation, 'raw'
        disabled = ARMS[arm]
        for key in EARLY + ('scope',):
            if key not in disabled and self.flags[key]:
                return 'unknown', key
        for key in ('modality', 'numeric'):
            if key not in disabled and self.flags[key]:
                return 'conflict', key
        if 'multiple_bounds' not in disabled and self.flags['multiple_bounds']:
            return 'unknown', 'multiple_bounds'
        if relation == 'conflict' and 'model_conflict' not in disabled:
            return 'conflict', 'model_conflict'
        if relation != 'consistent':
            return 'unknown', 'no_affirmation'
        if 'comparable_bounds' not in disabled and self.flags['comparable_bounds']:
            return 'unknown', 'comparable_bounds'
        return 'consistent', 'model_match'


def trace(rule, policy):
    a, b = clean(rule), clean(policy)
    l, r = describe(rule), describe(policy)
    x, y = subjects(a), subjects(b)
    left, right = limits(a), limits(b)
    modal = bool(MANDATE.search(a) and WEAK.search(b))
    # conflicts emits its modality message first, followed by numeric issues.
    issues = conflicts(a, b)
    if modal and (not issues or not issues[0].startswith('A mandatory action')):
        raise ValueError('Unexpected conflict order')
    terms = dict(rule_scope=SCOPE.findall(a), policy_scope=SCOPE.findall(b),
                 rule_qual=l.qualifications, policy_qual=r.qualifications,
                 rule_weak=WEAK.findall(a), policy_weak=WEAK.findall(b),
                 rule_bounds=l.bounds, policy_bounds=r.bounds)
    flags = dict(empty=not a or not b,
                 multiple_events=max(len(l.events), len(r.events)) > 1,
                 event=l.events != r.events,
                 qualification=bool(l.qualifications or r.qualifications),
                 trigger=set(l.triggers) != set(r.triggers),
                 action=bool(l.actions and r.actions and set(l.actions).isdisjoint(r.actions)),
                 subject=not l.events and bool(x or y) and x.isdisjoint(y),
                 scope=bool(terms['rule_scope'] or terms['policy_scope']),
                 modality=modal, numeric=bool(issues[int(modal):]),
                 multiple_bounds=any(len(v)>1 for v in [*left.values(), *right.values()]),
                 comparable_bounds=not left or left.keys() != right.keys())
    result = Trace(flags, terms)
    for relation in LABELS:
        actual = evaluate(SimpleNamespace(text=rule), SimpleNamespace(text=policy),
                          LegacyOpinion(relation=relation, reason='Offline parity check'))
        if STATUS[actual.status] != result.decide(relation, 'baseline')[0]:
            raise ValueError('Simulator diverged from review service')
    return result
