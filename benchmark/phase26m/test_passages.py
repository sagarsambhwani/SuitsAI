from benchmark.phase26m.run import cases, jobs, score, HERE, MODEL
from benchmark.phase26l.task import jobs as previous_jobs


def test_only_source_text_sent():
    prompt = next(previous_jobs())[1]['messages'][0]
    assert len(jobs()) == 8
    for (meta,params),(_,text,*gold) in zip(jobs(),cases(),strict=True):
        assert meta['arm']=='copy'
        assert params['messages']==[prompt,dict(role='user',content=text)]
        assert len(gold)==6 and all(phrase in text for phrase in gold)


def test_paired_replay():
    for name,model in [('local','LFM3'),('groq',MODEL)]:
        rows = score(HERE/f'26m-{name}.jsonl',model)
        assert len(rows)==8
        assert all(r['exact']==(not r['missed']) for r in rows)
