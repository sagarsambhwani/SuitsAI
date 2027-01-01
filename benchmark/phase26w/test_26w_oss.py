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


def test_only_completion_budget_changes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GROQ_API_KEY','offline')
    monkeypatch.setattr(oss.hosted.time,'sleep',lambda _: None)
    calls = []

    def capture(client, meta, body):
        calls.append((meta,body))
        return dict(meta,status=200,done_reason='stop')

    monkeypatch.setattr(oss.hosted,'call',capture)
    oss.run()
    oss.run_extended()
    assert len(calls)==40
    for (meta,body),(extended,request) in zip(calls[:20],calls[20:],strict=True):
        assert extended==dict(meta,max_completion_tokens=1024)
        assert body['max_completion_tokens']==300
        assert request==dict(body,max_completion_tokens=1024)


def test_reject_wrong_budget(tmp_path):
    meta,_ = next(oss.jobs())
    path = tmp_path/'mismatch.jsonl'
    path.write_text(json.dumps(dict(meta,model=oss.MODEL,max_completion_tokens=1024)))
    with pytest.raises(ValueError,match='Budget mismatch'):
        oss.audit(path)


def test_extended_replay():
    path = oss.ARCHIVE.with_name('26w-oss120b-1024-groq.jsonl')
    if not path.exists():
        pytest.skip('Private extended responses unavailable')
    assert oss.audit(path,1024)==json.loads((oss.HERE/'oss120b-1024.json').read_bytes())


def test_extended_archive_matches_original_inputs():
    old,new = [json.loads((oss.HERE/name).read_bytes())
               for name in ('oss120b.json','oss120b-1024.json')]
    assert old['model']==new['model']==oss.MODEL
    assert old['effort']==new['effort']=='low'
    assert (old['max_completion_tokens'],new['max_completion_tokens'])==(300,1024)
    for arm in ('baseline','constraint'):
        rows = new['arms'][arm]['cases']
        assert len(rows)==10
        for prev,row in zip(old['arms'][arm]['cases'],rows,strict=True):
            for key in ('case','input','expected'):
                assert prev[key]==row[key]
        valid = [r for r in rows if r['verdict']!='invalid']
        assert len(valid)==new['arms'][arm]['valid']
        assert (oss.recount(valid) if valid else None)==new['arms'][arm]['scored']
