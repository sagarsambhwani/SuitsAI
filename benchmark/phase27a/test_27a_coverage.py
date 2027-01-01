import json
from pathlib import Path

import pytest
from benchmark.phase27a import audit, public


def test_control_replay():
    result = audit.audit()
    assert result==json.loads((audit.HERE/'results.json').read_bytes())
    assert result['documents']==20 and result['actions']==17


def test_multiple_duties_count_individually():
    row = audit.trace('test',['The agency must file reports and publish notices.'],
                      ['file reports','publish notices'])
    assert len(row['anchors'])==2
    assert all(a['candidate'] for a in row['anchors'])


def test_page_break_is_not_filter_loss():
    row = audit.trace('test',['The agency must issue receipts','unless waived.'],['issue receipts'])
    assert row['anchors'][0]['candidate']
    assert row['first_context_loss']=='passages'


def test_invalid_reference():
    with pytest.raises(ValueError, match='unique'):
        audit.trace('test',['The agency must file reports.'],['missing'])


def test_public_targets_accounted_for():
    rows = json.loads((audit.HERE/'public.json').read_bytes())
    spec = public.manifest()
    assert sorted(r['target'] for r in rows)==list(range(len(spec['cases'])+1))
    assert {r['source'] for r in rows}==set(spec['sources'])


def test_public_replay():
    folder = Path('../VoyagerAI-phase26r/downloads')
    if not folder.is_dir():
        pytest.skip('Phase 26R PDF archive unavailable')
    assert public.audit(folder)==json.loads((audit.HERE/'public.json').read_bytes())
