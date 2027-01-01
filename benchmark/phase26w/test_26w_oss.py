import json

import httpx
import pytest

from benchmark.phase26groq.run import call
from benchmark.phase26w import oss


def test_invalid_json_code_only():
    error = {'code':'json_validate_failed','type':'invalid_request_error',
             'failed_generation':'do not log'}
    with httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(400,json={'error':error}))) as client:
        row = call(client,{'model':oss.MODEL},{})
    assert row['provider_code']==error['code']
    assert 'do not log' not in json.dumps(row)


def test_never_score_rejections(tmp_path):
    path = tmp_path/'responses.jsonl'
    rows = [dict(meta,model=oss.MODEL,status=400,error='HTTPStatusError')
            for meta,_ in oss.jobs()]
    path.write_text('\n'.join(map(json.dumps,rows)))
    for arm in oss.audit(path)['arms'].values():
        assert arm['scored'] is None and arm['valid']==0 and arm['attempted']==10
    rows[0]['model'] = 'other'
    path.write_text('\n'.join(map(json.dumps,rows)))
    with pytest.raises(ValueError,match='Input drift'):
        oss.audit(path)


def test_oss_uses_frozen_jobs(monkeypatch):
    def capture(batch,phase,schema,**kwargs):
        assert list(batch)==list(oss.jobs())
        assert schema==oss.STRUCTURED and phase=='26w-oss120b'
        assert kwargs==dict(model=oss.MODEL,effort='low',record_invalid=True)
    monkeypatch.setattr(oss.hosted,'main',capture)
    oss.run()


def test_oss_replay():
    if not oss.ARCHIVE.exists():
        pytest.skip('Private OSS responses unavailable')
    assert oss.audit(oss.ARCHIVE)==json.loads((oss.HERE/'oss120b.json').read_bytes())
