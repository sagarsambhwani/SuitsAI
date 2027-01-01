import json
from pathlib import Path
import pytest
from . import engine
from .release import guarded
from .trial import HERE, batch, panel, pdf
from .audit import audit
from .view import section, page


def fixture():
    case,pair = panel('local')[0]
    rows = {}
    for meta,_ in engine.jobs(pair):
        k = meta['input']
        kind = meta['stage']
        if kind=='compare':
            item = dict(rule_quote=case['rule'][0],policy_quote=case['policy'][0],
                        status='gap',reason='Different limits',draft=case['rule'][0])
            data = dict(findings=[item])
        else:
            item = dict(action='refund the closing balance',actor='bank',
                        deadline='within 7 days' if kind=='rule' else 'within 21 days',
                        condition='after account closure',exception='')
            data = dict(duties=[item])
        rows[k] = dict(meta,raw=json.dumps(data),done_reason='stop')
    return pair,rows


def test_evidence_required_and_drafts_checked():
    pair,rows = fixture()
    r = guarded(engine.evaluate(pair,rows))
    assert r['findings'][0]['draft'] and not r['uncovered']
    key = next(iter(pair[1]))
    original = json.loads(rows[key]['raw'])['findings'][0]
    for change in [dict(draft='No timing obligation'),dict(rule_quote='unseen'),
                   dict(policy_quote='refund the closing balance'),dict(status='aligned')]:
        rows[key]['raw'] = json.dumps(dict(findings=[dict(original,**change)]))
        r = guarded(engine.evaluate(pair,rows))
        assert not r['findings'][0]['draft'] and r['findings'][0]['status']=='review'
        assert r['uncovered']==[0]


def test_export_holds_mismatched_actors_and_conflicting_variants():
    pair,rows = fixture()
    r = engine.evaluate(pair,rows)
    r['policy']['sites'][0]['variants'][0]['fields']['actor']['text']='customer'
    assert not guarded(r)['findings'][0]['draft']
    assert r['findings'][0]['draft']
    r = engine.evaluate(pair,rows)
    r['findings'].append(dict(r['findings'][0],status='insufficient',draft=''))
    assert all(f['status']=='review' and not f['draft'] for f in guarded(r)['findings'])


def test_missing_comparison_is_visible():
    pair,rows = fixture()
    del rows[next(iter(pair[1]))]
    r = engine.evaluate(pair,rows)
    assert r['uncovered']==[0] and r['comparisons'][0]['count'] is None
    assert 'Invalid comparison' in section('test',r)


def test_untrusted_html_escaped():
    pair,rows = fixture()
    r = engine.evaluate(pair,rows)
    r['findings'][0]['reason']='<script>alert(1)</script>'
    html = page([section('<iframe>',r)],'local')
    assert '<script>' not in html and '<iframe>' not in html and '&lt;script&gt;' in html


def test_frozen_jobs():
    assert batch(panel('local'))==batch(panel('groq'))
    assert batch(panel('local'))[:3]==batch(panel('gemini'))
    assert len(batch(panel('local')))==17
    raw = pdf(['same'])
    with pytest.raises(ValueError):
        engine.plan(raw,raw)


def test_replay():
    data = json.loads((HERE/'results.json').read_bytes())
    if not all(Path(f'downloads/28-{provider}.jsonl').exists() for provider in data):
        pytest.skip('Original responses unavailable')
    assert audit(data)==data
