import json
from pathlib import Path
import pytest

from benchmark.phase27c import audit, pipeline
from benchmark.phase27c.run import ANZ, HERE, pdf, jobs, panel


def test_verified_offsets_and_rejections():
    parts = [dict(page=2,start=40,text='The issuer must issue\n  receipts.'),
             dict(page=3,start=0,text='unless waived.')]
    item = dict(actor='issuer',action='issue receipts',condition='',deadline='',exception='unless waived')
    def check():
        return pipeline.decode(parts,dict(raw=json.dumps(dict(duties=[item])),done_reason='stop'))
    result, = check()
    assert result['action']==dict(page=2,start=56,end=72,text='issue\n  receipts')
    assert result['exception']['page']==3
    item['actor']='inferred'
    assert check()==[None]
    item['actor']='issuer'
    parts[1]['text']+=' issuer'
    assert check()==[None]
    assert pipeline.decode(parts,dict(raw='{}',done_reason='length')) is None


def test_cap_and_deduplication():
    raw = pdf(['Notify the agency.','Storage is optional.','Members may opt out.'])
    _,selected,batch = pipeline.plan('a.pdf',raw)
    assert selected['adjacent']['skipped']==2
    assert len(batch)==3
    _,full,all_jobs = pipeline.plan('a.pdf',raw,None)
    assert len(all_jobs)==len(full['adjacent']['keys'])==5
    assert set(batch)<=set(all_jobs)


def test_no_unrelated_join_credit():
    statement = dict(action=dict(page=1,start=0,end=4,text='send notice'),
                     exception=dict(page=2,start=0,end=6,text='except on holidays'))
    result = audit.score(dict(keys=['x'],skipped=0),{'x':([],None)},{'x':[statement]},
                         [['','send notice','','','']])
    assert result['complete']==0 and result['cross_page']==result['incomplete_or_wrong']==1


def test_replay_and_source_separation():
    results = json.loads((HERE/'results.json').read_bytes())
    for r in results.values():
        assert r['matched']==audit.totals(r['docs'][:2])
        assert r['labelled']==audit.totals([d for d in r['docs'] if d['labelled']])
    if not ANZ.exists() or not all(Path(f'downloads/27c-{p}.jsonl').exists() for p in results):
        pytest.skip('Original archives not available')
    data = panel()
    assert len(list(jobs(data)))==20
    assert len(list(jobs(data,True)))==6
    for meta,params in jobs(data):
        assert set(meta)=={'case','input'}
        assert all(set(p)=={'page','text'} for p in json.loads(params['messages'][1]['content']))
    assert audit.audit(results)==results


def test_local_export_does_not_cite_part_of_a_word():
    parts = [dict(page=1,start=4,text='deliver')]
    assert pipeline.cite(parts,'deliver',['The delivery']) is None
    assert pipeline.cite(parts,'deliver',['The deliver!'])['start']==4
    assert pipeline.cite(parts,'deliver',['predeliver']) is None
