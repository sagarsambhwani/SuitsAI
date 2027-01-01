"""Recalculate document coverage and anchored duty matches from local archives."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmark.phase27c.audit import matches
from benchmark.phase27c.pipeline import FIELDS
from benchmark.phase27c.gemini import MODEL as HYDROGEN
from .document import report
from .run import HERE, MODEL, jobs, panel

MODELS = {'local':'LFM3','groq':MODEL,'gemini':HYDROGEN}


def score(result,gold):
    stats = dict(pages=result['pages'],covered=result['covered_pages'],
                 unseen=sum(result['unseen_by_page']),windows=result['selected'],
                 skipped=result['skipped'],invalid=len(result['invalid']),
                 empty=len(result['empty']),rejected=len(result['rejected']),
                 sites=len(result['sites']),duplicates=result['duplicates'],
                 disagreements=result['disagreements'])
    if gold is None:
        return stats
    found,complete,clean = set(),set(),set()
    unmatched = 0
    for site in result['sites']:
        a = site['action']
        hit = [i for i,r in enumerate(gold) if a['page']==r[0] and matches(site,'action',r[2])]
        if len(hit)!=1:
            unmatched+=1
            continue
        i = hit[0]
        found.add(i)
        for variant in site['variants']:
            if all(matches(variant['fields'],k,v) for k,v in zip(FIELDS,gold[i][1:],strict=True)):
                complete.add(i)
                if not site['disagreement']:
                    clean.add(i)
    return dict(stats,expected=len(gold),found=len(found),missed=len(gold)-len(found),
                complete=len(complete),unambiguous=len(clean),unmatched=unmatched)


def replay(data,name,path):
    chosen = data[:1] if name=='gemini' else data
    rows = {}
    for line,(meta,_) in zip(path.read_bytes().splitlines(),jobs(chosen),strict=True):
        row = json.loads(line)
        if (row.get('model')!=MODELS[name] or any(row.get(k)!=v for k,v in meta.items())
                or (name!='local' and row.get('status')!=200)):
            raise ValueError('Incomplete or mismatched response')
        rows[meta['input']] = row
    docs = []
    totals = {'preview':Counter(),'full':Counter()}
    for i,(doc,gold) in enumerate(chosen,1):
        entry = dict(case=i,sha256=doc[0],labelled=gold is not None)
        for arm,limit in [('preview',3),('full',None)]:
            r = report(doc,rows,limit)
            entry[arm] = score(r,gold)
            if gold is not None:
                totals[arm].update(entry[arm])
        docs.append(entry)
    return dict(model=MODELS[name],requests=len(rows),labelled=totals,documents=docs)


def audit(names):
    data = panel()
    return {name:replay(data,name,Path('downloads')/f'27d-{name}.jsonl') for name in names}


if __name__=='__main__':
    results = audit(sys.argv[1:] or MODELS)
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    for name,result in results.items():
        print(name,json.dumps(result['labelled']))
