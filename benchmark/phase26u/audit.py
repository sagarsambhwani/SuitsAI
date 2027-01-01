"""Use Phase 26T evidence checks and compare each verdict against its baseline."""
import json
from pathlib import Path

from benchmark.phase26t.audit import assess, summarize, totals
from .run import HERE, jobs, manifest, hosted


def paired(arms):
    rows = []
    for a,b in zip(arms['baseline'],arms['check'],strict=True):
        if (a['case'],a['expected'])!=(b['case'],b['expected']):
            raise ValueError('Unpaired question')
        rows.append(dict(case=a['case'],expected=a['expected'],before=a['verdict'],
                         after=b['verdict'],source=a['bank'],
                         before_supported=bool(totals([a])['supported']),
                         after_supported=bool(totals([b])['supported'])))
    return rows


def score(rows):
    return dict(**summarize(rows),all=totals(rows),
                false_matches_on_unknown=sum(r['expected']=='insufficient'
                                              and r['verdict']=='aligned' for r in rows),
                deferrals=sum(r['verdict']=='insufficient' for r in rows))


def replay(path,model):
    arms = {'baseline':[], 'check':[]}
    spec = manifest()
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(),strict=True):
        row = json.loads(line)
        if (row['model']!=model or any(row.get(k)!=v for k,v in meta.items())
                or (model==hosted.MODEL and row.get('status')!=200)):
            raise ValueError('Wrong model, order or input')
        ref = spec['cases'][meta['case']-1]
        arms[meta['arm']].append(assess(ref,spec['rules'][ref[0]],row))
    return dict(pairs=paired(arms),scores={k:score(v) for k,v in arms.items()},cases=arms)


def audit():
    return {name:replay(Path('downloads')/f'26u-{name}.jsonl',model)
            for name,model in [('local','LFM3'),('groq',hosted.MODEL)]}


if __name__=='__main__':
    results = audit()
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    for name,group in results.items():
        for arm,stats in group['scores'].items():
            print(name,arm,stats['all'],stats['false_matches_on_unknown'],stats['deferrals'])
        for row in group['pairs']:
            print(row['case'],row['expected'],row['before'],row['after'],
                  row['before_supported'],row['after_supported'])
