"""Verify the recorded passages and distinguish evidence loss from comparison errors."""
from collections import Counter
from pathlib import Path
import json
import sys

from services.review.scope import candidates, units
from .run import HERE, coords, digest, ingest, read, require, select, sources

DECISIONS = {'possible_gap': 'gap', 'bounds_consistent': 'match', 'insufficient': 'uncertain'}


def normalize(text):
    return ' '.join(text.casefold().split())


def contains(text, anchors):
    return bool(anchors) and all(normalize(a) in normalize(text) for a in anchors)


def result(row, marks, expected):
    if 'error' in row:
        return row['stage'] + '_error'
    if not marks['page']:
        return 'page_anchor'
    if not marks['unit']:
        return 'segmentation'
    if not marks['eligible']:
        return 'filter'
    if not marks['top3']:
        return 'ranking'
    if not marks['first']:
        return 'selection'
    if DECISIONS[row['finding']['status']] != expected:
        return 'comparison'
    return 'provisional_hit'


def trace(row, ref, data, master):
    key, p, num, end, gold, expected, anchors, _ = ref
    rule = select(master, p, num, end)
    require(row['rule'] == coords(rule), 'Rule citation drift')
    marks = {}
    try:
        doc = ingest(key+'.pdf', data[key])
    except ValueError as exc:
        require(row['stage'] == 'ingest' and str(exc) == row['message'], 'Ingestion changed')
    else:
        require(row['pages'] == len(doc.read()), 'Page count changed')
        page = doc.read()[gold-1]
        pool = list(candidates(doc, rule.text))
        def hit(span):
            return span.page == gold and contains(span.text, anchors)
        marks.update(page=contains(page.text, anchors), unit=any(map(hit, units(page))),
                     eligible=any(map(hit, pool)), count=len(pool))
        if 'hits' in row:
            hits = row['hits']
            require(len(hits) == min(3, len(pool)), 'Missing suggestions')
            require(len({(v['page'], v['start']) for v in hits}) == len(hits), 'Duplicate hit')
            require(hits == sorted(hits, key=lambda v: -v['similarity']), 'Order changed')
            selected = []
            for v in hits:
                location = {k: x for k, x in v.items() if k != 'similarity'}
                matches = [h for h in pool if coords(h) == location]
                require(len(matches) == 1, 'Unverifiable suggestion')
                selected.append(hit(matches[0]))
            marks.update(top3=any(selected), first=bool(selected and selected[0]))
    return dict(id=key, expected=expected, actual=row.get('finding', {}).get('status'),
                first_loss=result(row, marks, expected), **marks)


def audit(folder):
    refs = read('references.json')
    rows = [json.loads(s) for s in (HERE/'responses.jsonl').read_bytes().splitlines()]
    require(len(rows) == len(set(r['id'] for r in rows)) == 10, 'Incomplete archive')
    require([r['id'] for r in rows] == [r[0] for r in refs], 'References changed')
    data = sources(folder)
    require(read('../exposure/phase26f.json')['sources'] ==
            {'26f-'+k: digest(v) for k, v in data.items()}, 'Exposure mismatch')
    master = ingest('master.pdf', data['master'])
    return [trace(r, ref, data, master) for r, ref in zip(rows, refs, strict=True)]


if __name__ == '__main__':
    traces = audit(Path(sys.argv[1]))
    if sys.argv[2:] == ['--record']:
        with (HERE/'results.json').open('x', encoding='utf8') as stream:
            print(json.dumps(traces, indent=2), file=stream)
    require(traces == read('results.json'), 'Scores changed')
    for t in traces:
        print(t['id'], t['first_loss'], t['actual'], t.get('count'))
    print(Counter(t['first_loss'] for t in traces))
