"""Record and replay retrieval measurements without calling a model."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmark.phase26f.audit import contains
from benchmark.phase26f.run import coords
from services.review.preservation import rankings, windows
from services.review.scope import candidates
from .run import HERE, SCANS, digest, fingerprint, inputs, read, references, require

METHODS = ['default', 'dense', 'lexical', 'combined']


def score(rank, pool, position, markers):
    def hit(w):
        return w.page == position and contains(w.text, markers)

    def suggestion(w):
        return dict(**coords(w), reader=getattr(w, 'reader', 'pypdf'), hit=hit(w))

    return dict(count=len(pool), eligible=any(map(hit, pool)),
                top=[suggestion(pool[i]) for i in rank[:3]])


def evaluate(folder, archive, keys):
    frozen = {r['id']: r for r in map(json.loads,
              (HERE.parent/'phase26f/responses.jsonl').read_bytes().splitlines())}
    traces = []
    for k, doc, refs, queries in inputs(folder, keys):
        out = archive[k]
        require(out['key'] == k and out['pages'] == fingerprint(doc.read()) and
                out['queries'] == [digest(q.encode()) for q in queries], 'Input drift')
        pool = windows(doc.read())
        for span in pool:
            span.verify(doc.pages[span.page-1])
        for i, (ref, query, scores) in enumerate(zip(refs, queries, out['scores'], strict=True)):
            _, p, num, _, target, anchors = ref
            baseline = [] if k in SCANS else list(candidates(doc, query))
            if k in frozen:
                lookup = {(w.page, w.start): j for j, w in enumerate(baseline)}
                order = []
                for h in frozen[k].get('hits', []):
                    j = lookup[h['page'], h['start']]
                    require(coords(baseline[j]) == {a: h[a] for a in coords(baseline[j])},
                            'Original suggestion drift')
                    order.append(j)
            else:
                sims = out['default'][i]
                require(len(sims) == len(baseline), 'Original candidates changed')
                order = sorted(range(len(sims)), key=sims.__getitem__, reverse=True)
            arms = {'default': score(order, baseline, target, anchors)}
            for name, ranking in rankings(query, [w.text for w in pool], scores).items():
                arms[name] = score(ranking, pool, target, anchors)
            page = doc.pages[target-1]
            traces.append(dict(key=k, paragraph=num, target=target, reader=page.reader,
                               failed_pages=[p.number for p in doc.read() if p.error],
                               page_hit=contains(page.text, anchors), methods=arms))
    return traces


def summarize(rows):
    stats = {}
    for label, selected in [('prior', rows[:10]), ('fresh', rows[10:])]:
        metrics = Counter(n=len(selected), page=sum(r['page_hit'] for r in selected))
        for r in selected:
            for name in METHODS:
                arm = r['methods'][name]
                hits = arm['top']
                require(len(hits) <= min(3, arm['count']), 'Too many suggestions')
                require(not any(h['hit'] for h in hits) or arm['eligible'], 'Impossible hit')
                require(not arm['eligible'] or r['page_hit'], 'Missing page evidence')
                metrics[name+'_eligible'] += int(arm['eligible'])
                metrics[name+'_first'] += int(bool(hits and hits[0]['hit']))
                metrics[name+'_three'] += int(any(h['hit'] for h in hits))
        stats[label] = dict(metrics)
    return stats


def check(rows):
    expected = [(r[0], r[2], r[4]) for r in references()]
    require(len(rows) == len(set(expected)) == 18 and
            [(r['key'], r['paragraph'], r['target']) for r in rows] == expected, 'Pair drift')
    return summarize(rows)


def main():
    keys = list(dict.fromkeys(r[0] for r in references()))
    if sys.argv[1:]:
        save = '--record' in sys.argv
        scores = ({k: json.loads(Path('downloads', k+'.scores').read_bytes()) for k in keys}
                  if save else read('scores.json'))
        rows = evaluate(Path(sys.argv[1]), scores, keys)
        metrics = check(rows)
        if save:
            for name, obj in [('scores', scores), ('results', rows), ('metrics', metrics)]:
                with (HERE/(name+'.json')).open('x', encoding='utf8') as f:
                    print(json.dumps(obj, indent=None if name == 'scores' else 2), file=f)
        require(rows == read('results.json'), 'Retrieval drift')
    metrics = check(read('results.json'))
    require(metrics == read('metrics.json'), 'Score drift')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
