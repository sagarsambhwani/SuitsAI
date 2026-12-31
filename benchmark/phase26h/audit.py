"""Recount the saved answers and optionally rebuild every ranking from the PDFs."""
from pathlib import Path
import json
import sys

from services.review.models import LegacyOpinion, LocalModels
from .run import HERE, coords, prepared, read, require, workflow

STATUS = {'possible_gap': 'conflict', 'bounds_consistent': 'consistent',
          'insufficient': 'unknown'}


def audit(rows, sources=None):
    refs = read('cases.json')
    require(len(refs) == 14, 'Case count')
    if sources:
        plan = [(info, query, arm, window) for info, query, tests in prepared(*sources)
                for arm, window in tests.items()]
        require(len(rows) == len(plan), 'Run count changed')
        for r, (info, query, arm, window) in zip(rows, plan, strict=True):
            require(r['arm'] == arm and all(r[k] == v for k, v in info.items()),
                    'Input or ranking changed')
            require(r['passage'] == (coords(window) if window else None), 'Passage changed')
            if 'opinion' in r:
                opinion = LegacyOpinion.model_validate(r['opinion'])
                require(workflow(query, window, opinion) == r['workflow'], 'Decision drift')

    details, diagnostics = [], []
    expected_order = []
    for row in rows:
        i = row['case']
        require(1 <= i <= len(refs), 'Unexpected case')
        key, topic, kind, label, page, anchors = refs[i-1]
        require([key, topic, kind] == [row[k] for k in ('key','topic','kind')], 'Wrong reference')
        require(row['model'] == LocalModels.model and len(row['top']) <= 3, 'Run drift')
        is_first = row['arm'] == 'first'
        hit = bool(row['top'] and row['top'][0]['hit'])
        if is_first:
            expected_order.append((i, 'first'))
            if row['eligible'] and not hit:
                expected_order.append((i, 'diagnostic'))
            if row['top']:
                require(row['passage'] == {k:v for k,v in row['top'][0].items() if k!='hit'},
                        'Substituted answer')
        else:
            require(row['arm'] == 'diagnostic' and page and not hit and row['eligible'],
                    'Unexpected diagnostic')
        require(not row['eligible'] or (page and anchors), 'Negative marked eligible')
        require(all(not h['hit'] or (h['page']==page and row['eligible']) for h in row['top']),
                'Invalid hit')
        valid = 'opinion' in row and 'error' not in row and bool(row['passage'])
        raw = LegacyOpinion.model_validate(row['opinion']).relation if valid else 'unscored'
        status = STATUS[row['workflow']['status']] if valid else 'unscored'
        detail = dict(case=i, expected=label, target=page, first=hit,
                      three=any(h['hit'] for h in row['top']), raw=raw, review=status)
        (details if is_first else diagnostics).append(detail)
    require([d['case'] for d in details] == list(range(1,15)), 'Missing or repeated case')
    require([(r['case'],r['arm']) for r in rows] == expected_order, 'Unexpected order')
    positive = [d for d in details if d['target']]
    negative = [d for d in details if not d['target']]
    metrics = dict(n=len(details), with_reference=len(positive),
                   first=sum(d['first'] for d in positive), three=sum(d['three'] for d in positive))
    for method in ('raw','review'):
        def count(items):
            return sum(d[method] == d['expected'] for d in items)
        metrics[method] = dict(correct=count(details),
            correct_with_first_hit=count([d for d in positive if d['first']]),
            conflicts_found=count([d for d in details if d['expected']=='conflict']),
            false_clearances=[d['case'] for d in details if d['expected']!='consistent'
                              and d[method]=='consistent'],
            unsupported=[d['case'] for d in negative if d[method] in ('conflict','consistent')],
            negative_abstentions=count(negative), diagnostic_correct=count(diagnostics),
            unscored=sum(d[method]=='unscored' for d in details))
    return dict(metrics=metrics, details=details, diagnostics=diagnostics)


if __name__ == '__main__':
    args = sys.argv[1:]
    record = '--record' in args
    source = (Path(args[0]), Path(args[1])) if args else None
    archive = HERE/'responses.jsonl'
    path = Path('downloads/out.jsonl') if record else archive
    rows = [json.loads(s) for s in path.read_bytes().splitlines()]
    report = audit(rows, source)
    if record:
        with archive.open('x', encoding='utf8') as out:
            for row in rows:
                print(json.dumps(row), file=out)
        with (HERE/'results.json').open('x', encoding='utf8') as out:
            print(json.dumps(report, indent=2), file=out)
    require(read('results.json') == report, 'Recount mismatch')
    print(report['metrics'])
