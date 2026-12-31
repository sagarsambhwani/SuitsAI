import json

import pytest

from benchmark.phase26q.run import HERE, REVIEW, cases, jobs, read
from benchmark.phase26q.audit import inspect, changes, results


def reply(actions):
    return dict(raw=json.dumps(dict(actions=actions)),done_reason='stop')


def test_targets_hidden_and_draft_bound():
    drafts = read(HERE,'local')
    for (_,text,_),(_,p),(_,q),draft in zip(cases(),jobs(),jobs(drafts),drafts,strict=True):
        assert p['messages'][1:]==[dict(role='user',content=text)]
        assert q['messages']==p['messages']+[
            dict(role='assistant',content=draft['raw']),dict(role='user',content=REVIEW)]
    assert list(jobs(drafts))[0][0]!=list(jobs(drafts[::-1]))[0][0]


def test_references_locatable():
    for _,text,refs in cases():
        items = [dict(quote=q,label=l,actor=a,exception=e[0] if e else '')
                 for q,l,a,*e in refs]
        counts,ids,_ = inspect(text,refs,reply(items))
        assert counts['exact'] and len(ids['complete'])==len(refs)


def test_equal_total_hides_loss():
    _,text,refs = cases()[0]
    ids = []
    for q,l,a,*e in refs:
        item = dict(quote=q,label=l,actor=a,exception=e[0] if e else '')
        ids.append(inspect(text,refs,reply([item]))[1])
    diff = changes(*ids)
    assert diff['complete']==dict(added=[refs[1][0]],lost=[refs[0][0]])
    assert diff['exceptions']['lost']==[refs[0][0]]


def test_extras_and_false_duties():
    _,text,refs = cases()[0]
    action = dict(quote=refs[1][0],label='required',actor='Board',exception='')
    counts,ids,_ = inspect(text,refs,reply([action,action]))
    assert counts['extra_required']==counts['false_duty']==1
    assert sum(ids['required_errors'].values())==2


def test_replay_and_drift(tmp_path):
    assert json.loads((HERE/'results.json').read_bytes())==results()
    first = read(HERE,'local')
    (tmp_path/'26q-review-local.jsonl').write_bytes((HERE/'26q-review-local.jsonl').read_bytes())
    first[0]['raw']='{}'
    with pytest.raises(ValueError):
        read(tmp_path,'local',first)
