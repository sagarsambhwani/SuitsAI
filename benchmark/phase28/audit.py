"""Grade frozen results independently of later export guards."""
from collections import Counter
import json
from .trial import replay, MODELS, HERE
from .view import page, section
from .release import guarded


def grade(case,result):
    grades = []
    for i,(expected,a,b) in enumerate(case['gold'],1):
        proposed = [f for f in result['findings'] if f['page']==i]
        kept = [f for f in proposed if not f['flags']]
        ok = len(kept)==1 and kept[0]['status']==expected
        if ok:
            ok = all(term in kept[0]['quotes'][side]['text'].casefold()
                     for term,side in [(a,'rule'),(b,'policy')])
        grades.append(dict(page=i,expected=expected,raw=[f['proposed'] for f in proposed],
                           retained=[f['status'] for f in kept],correct=ok,
                           rejected=len(proposed)-len(kept),
                           missing_citations=sum(not all(f['quotes'].values()) for f in proposed)))
    return dict(title=case['title'],pages=grades,uncovered=len(result['uncovered']),
                invalid=sum(t['count'] is None for t in result['comparisons']),
                rejected_extractions=sum(len(result[k]['rejected']) for k in ('rule','policy')))


def audit(names):
    return {name:[grade(case,r) for case,r in replay(name)] for name in names}


def export(name,examples):
    sections = []
    for case,r in examples:
        suffix = ' ? wording only, RBI summary and bank excerpt' if 'sources' in case else ' ? fictional'
        sections.append(section(case['title']+suffix,guarded(r),case.get('sources',[])))
    (HERE/(name+'.html')).write_text(page(sections,MODELS[name],True),encoding='utf8')


if __name__=='__main__':
    results = {}
    for name in MODELS:
        examples = replay(name)
        export(name,examples)
        results[name] = [grade(c,r) for c,r in examples]
        rows = [g for case in results[name] for g in case['pages']]
        print(name,len(rows),sum(g['correct'] for g in rows),sum(g['rejected'] for g in rows),
              sum(g['missing_citations'] for g in rows),Counter(x for g in rows for x in g['retained']))
    (HERE/'results.json').write_text(json.dumps(results,indent=2)+'\n')
