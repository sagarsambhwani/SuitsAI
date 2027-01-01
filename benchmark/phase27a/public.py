"""Locate previously frozen public source spans without passing them to the filter."""
import json
from pathlib import Path
import sys
from pypdf.errors import DependencyError

from benchmark.phase26r.run import manifest, passages as references
from services.review.documents import ingest, passages, obligations

HERE = Path(__file__).parent


def audit(folder):
    spec = manifest()
    inputs = list(references(folder, spec))
    targets = [('rule', spec['rule'][0], inputs[0]['regulation'])]
    targets.extend((case[0],case[1],src['policy'])
                   for case,src in zip(spec['cases'],inputs,strict=True))
    rows = []
    for key in spec['sources']:
        raw = (folder/(key+'.pdf')).read_bytes()
        try:
            doc = ingest(key+'.pdf',raw)
        except (ValueError, DependencyError) as exc:
            for i,(name,page,span) in enumerate(targets):
                if name==key:
                    rows.append(dict(source=key,target=i,page=page,length=len(span),
                                     status='ingest',error=str(exc)))
            continue
        pages = doc.read()
        windows = list(passages(doc))
        candidates = [p for p,*_ in obligations(doc)]
        for i,(name,page,span) in enumerate(targets):
            if key!=name:
                continue
            if not span.strip():
                raise ValueError("Empty reference")
            def present(items):
                return any(p.page==page and span in ' '.join(p.text.split()) for p in items)
            status = ('page_mismatch' if page>len(pages) or
                      span not in ' '.join(pages[page-1].text.split()) else
                      'passages' if not present(windows) else
                      'filter' if not present(candidates) else 'retained')
            row = dict(source=key,target=i,page=page,length=len(span),status=status)
            if status=='page_mismatch' and page<=len(pages):
                row['matches_without_spaces'] = ''.join(span.split()) in ''.join(pages[page-1].text.split())
            rows.append(row)
    return rows


if __name__=='__main__':
    data = audit(Path(sys.argv[1]))
    (HERE/'public.json').write_text(json.dumps(data,indent=2)+'\n')
    for row in data:
        print(row)
