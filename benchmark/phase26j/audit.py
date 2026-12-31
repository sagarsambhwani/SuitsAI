"""Audit the 26I first-choice results without rerunning a model."""
import argparse
from collections import Counter
import json
from pathlib import Path

from benchmark.phase26h.run import prepared, digest, read as old, HERE as H, require
from services.review.models import LegacyOpinion
from .engine import trace, LABELS, ARMS

HERE = Path(__file__).parent


def read(file):
    return json.loads((HERE/file).read_bytes())


def original(lab=None, originals=None):
    refs = old('cases.json')
    saved = [json.loads(s) for s in (H/'responses.jsonl').read_bytes().splitlines()
             if s.strip() and json.loads(s)['arm'] == 'first']
    predictions = read('predictions.json')
    require(len(predictions) == 8 and len(saved) == len(refs) == 14, 'Incomplete baseline')
    if lab:
        require(json.loads((lab/'reference.json').read_bytes()) == refs, 'Label change')
        jobs = json.loads((lab/'queries.json').read_bytes())
        for name, item in predictions.items():
            data = (lab/(name+'.jsonl')).read_bytes()
            require(digest(data) == item['sha256'], 'Model archive changed')
            responses = [json.loads(s) for s in data.splitlines()]
            require([r['key'] for r in responses] == [j['key'] for j in jobs], 'Order')
            require(all(r['finish']=='stop' and r['model']==name for r in responses), 'Run')
            votes = [LegacyOpinion.model_validate_json(r['raw']).relation
                     for r in responses if r['key'].isdigit()]
            require(votes == item['relations'], 'Prediction changed')
        pairs = [json.loads(j['request']['messages'][1]['content'])
                 for j in jobs if j['key'].isdigit()]
    else:
        pairs = [dict(rule=q, policy=tests['first'].text)
                 for _, q, tests in prepared(*originals)]
    for i, (pair, ref, row) in enumerate(zip(pairs, refs, saved, strict=True), 1):
        require(i == row['case'] and digest(pair['rule'].encode())==row['query']
                and digest(pair['policy'].encode())==row['passage']['hash'], 'Source drift')
        yield str(i), pair['rule'], pair['policy'], ref[3], {
            name: v['relations'][i-1] for name,v in predictions.items()}


def controls(folder):
    import pymupdf
    texts = {}
    for key, meta in read('sources.json').items():
        raw = (folder/(key+'.pdf')).read_bytes()
        require(digest(raw)==meta['sha256'], 'Wrong PDF')
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            text = ' '.join(pdf[meta['page']-1].get_text().split())
        a = text.index(meta['start'])
        text = text[a:text.index(meta['end'], a)].strip()
        require(digest(text.encode())==meta['text_hash'], 'Reader drift')
        texts[key] = text
    rule = texts.pop('instrument')
    for key, policy in texts.items():
        yield key, rule, policy, 'unknown', {x:x for x in LABELS}


def inspect(group, cases):
    result = []
    for key, rule, policy, expected, votes in cases:
        t = trace(rule, policy)
        result.append(dict(group=group, case=key, expected=expected, votes=votes,
                           flags=t.flags, terms=t.terms))
    return result


def summarize(cases):
    from .engine import Trace
    totals = {}
    for arm in ARMS:
        c = Counter()
        for case in cases:
            t = Trace(case['flags'],case['terms'])
            gold = case['expected']
            for vote in case['votes'].values():
                value, gate = t.decide(vote, arm)
                c['total'] += 1
                c['gate_'+gate] += 1
                c['decisive'] += value != 'unknown'
                c['correct'] += value==gold
                c['changed'] += value != t.decide(vote, 'baseline')[0]
                c['overrode_unknown'] += vote=='unknown' and value!='unknown'
                c['missed_conflicts'] += gold=='conflict' and value!='conflict'
                c['missed_matches'] += gold=='consistent' and value!='consistent'
                c['correct_gap'] += value==gold=='conflict'
                c['correct_match'] += value==gold=='consistent'
                c['wrong_gap'] += value=='conflict' and gold!='conflict'
                c['wrong_match'] += value=='consistent' and gold!='consistent'
                c['deferred_known'] += value=='unknown' and gold!='unknown'
                c['deferred_unknown'] += value==gold=='unknown'
                c['unsupported'] += (case['group']=='archive' and int(case['case'])>=11
                                     and value!='unknown')
        totals[arm] = dict(c)
    return totals


def report(groups):
    return {g:summarize(rows) for g, rows in groups.items()}


def main():
    cli = argparse.ArgumentParser()
    paths = cli.add_mutually_exclusive_group()
    paths.add_argument('--lab', type=Path)
    paths.add_argument('--originals', nargs=2, type=Path)
    cli.add_argument('--pdfs', type=Path)
    cli.add_argument('--record', action='store_true')
    args = cli.parse_args()
    if args.lab or args.originals:
        require(args.pdfs, 'Need new source PDFs')
        groups = dict(archive=inspect('archive', original(args.lab, args.originals)),
                      fresh=inspect('fresh',controls(args.pdfs)),
                      synthetic=inspect('synthetic',((*r,{v:v for v in LABELS})
                                                      for r in read('probes.json'))))
        if args.record:
            with (HERE/'traces.json').open('x',encoding='utf8') as f:
                print(json.dumps(groups,indent=2), file=f)
        require(groups==read('traces.json'), 'Trace drift')
    else:
        require(not args.record, 'Cannot record without original inputs')
        groups=read('traces.json')
    scores=report(groups)
    if args.record:
        with (HERE/'results.json').open('x',encoding='utf8') as f:
            print(json.dumps(scores,indent=2),file=f)
    require(scores==read('results.json'), 'Recount changed')
    for a,s in scores['archive'].items():
        print(a, *(s[k] for k in ['correct_match','correct_gap','wrong_match','wrong_gap',
                                'unsupported','overrode_unknown','deferred_known','deferred_unknown']))


if __name__=='__main__':
    main()
