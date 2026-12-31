import json
from collections import Counter

from benchmark.phase26n.run import HERE, LABELS, cases, decode, hosted, jobs, replay


def test_inputs():
    assert Counter(r[-1] for r in cases())==dict.fromkeys(LABELS,4)
    assert len(set(r[1] for r in cases()))==8
    for (_,p),(_,text,target,_) in zip(jobs(),cases(),strict=True):
        assert json.loads(p['messages'][1]['content'])==dict(passage=text,target=target)


def test_invalid_output_is_not_unclear():
    for raw in ['{}','null','{"label":"yes"}','{"label":"unclear","x":1}']:
        assert decode(dict(raw=raw,done_reason='stop'))=='invalid'
    assert decode(dict(raw='{"label":"unclear"}',done_reason='length'))=='invalid'


def test_paired_results():
    for name,model in [('local','LFM3'),('groq',hosted.MODEL)]:
        votes = list(replay(HERE/f'26n-{name}.jsonl',model))
        assert len(votes)==12 and set(votes)<=set(LABELS+['invalid'])
