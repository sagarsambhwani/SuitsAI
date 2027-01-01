"""Measure source coverage separately from interpretation and retrieval."""
from collections import Counter
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re

import pymupdf
from pypdf.errors import DependencyError, PdfReadError

from benchmark.phase26l.task import cases
from benchmark.phase27a.audit import pdf
from services.review.documents import ingest
from .selector import arms, Span

HERE = Path(__file__).parent


def norm(text):
    return ' '.join(text.split())


def locate(text, phrase, page, edge=None):
    # Translate normalized positions back to the unmodified page.
    body = norm(text)
    if not phrase:
        return 'empty'
    if edge=='tail':
        at = len(body)-len(phrase) if body.endswith(phrase) else -1
    elif edge=='head':
        at = 0 if body.startswith(phrase) else -1
    else:
        at = body.find(phrase)
        if at>=0 and body.find(phrase,at+1)>=0:
            return 'duplicate'
    if at<0:
        return 'mismatch'
    offsets = [m.start() for m in re.finditer(r'\S|\s+',text.rstrip())]
    if text[:1].isspace():
        offsets = offsets[1:]
    return Span(page,offsets[at],offsets[at+len(phrase)-1]+1)


def covers(window, target):
    return all(any(s.page==t.page and s.start<=t.start and t.end<=s.end
                   for s in window) for t in target)


def measure(doc, probes):
    pool = arms(doc)
    costs = {name:dict(windows=len(items),characters=sum(s.end-s.start for w in items for s in w))
             for name,items in pool.items()}
    stats = {}
    for kind,targets in probes.items():
        counts = Counter(total=len(targets),matched=0,**dict.fromkeys(pool,0))
        for target in targets:
            error = next((s for s in target if isinstance(s,str)),None)
            if error:
                counts[error]+=1
                continue
            counts['matched']+=1
            for name,items in pool.items():
                counts[name]+=int(any(covers(w,target) for w in items))
        stats[kind] = dict(counts)
    return dict(cost=costs,probes=stats)


def public(raw, name):
    with pymupdf.open(stream=raw,filetype='pdf') as ref:
        blocks = [(i,norm(b[4])) for i,page in enumerate(ref,1)
                  for b in page.get_text('blocks') if b[6]==0 and 60<=len(norm(b[4]))<=420]
        edges = [norm(page.get_text()) for page in ref]
    try:
        doc = ingest(name+'.pdf',raw)
    except (ValueError,DependencyError,PdfReadError) as exc:
        return dict(error=str(exc),pages=len(edges),blocks=len(blocks),edges=len(edges)-1)
    pages = [p.text for p in doc.read()]
    if len(pages)!=len(edges):
        return dict(error='page count',pages=len(edges),blocks=len(blocks),edges=len(edges)-1)
    probes = dict(blocks=[(locate(pages[i-1],text,i),) for i,text in blocks],
                  edges=[(locate(pages[i-1],a[-160:],i,'tail'),
                          locate(pages[i],b[:160],i+1,'head'))
                         for i,(a,b) in enumerate(pairwise(edges),1)])
    return dict(pages=len(pages),**measure(doc,probes))


def controls():
    inputs = [([text],[action] if action else []) for text,_,_,action,*_ in cases()]
    inputs.extend(json.loads((HERE.parent/'phase27a/controls.json').read_bytes()))
    rows = []
    for texts,actions in inputs:
        doc = ingest('control.pdf',pdf(texts))
        pages = doc.read()
        if [p.text.strip() for p in pages]!=texts:
            raise ValueError('Control extraction drift')
        anchors = [(locate(p.text,a,p.number),) for a in actions for p in pages if a in p.text]
        if len(anchors)!=len(actions):
            raise ValueError('Control anchor drift')
        full = tuple(locate(p.text,norm(p.text),p.number) for p in pages)
        rows.append(measure(doc,dict(actions=anchors,context=[full]*len(actions),
                                     negatives=[] if actions else [full])))
    return rows


def summarize(rows):
    result = {}
    for row in rows:
        if 'error' in row:
            continue
        for group in ('cost','probes'):
            for key,values in row[group].items():
                result.setdefault(key,Counter()).update(values)
    return result


def audit(folder):
    records = {}
    for key,source in json.loads((HERE/'manifest.json').read_bytes())['files'].items():
        if source['excluded']:
            continue
        raw = (folder/(key+'.pdf')).read_bytes()
        if sha256(raw).hexdigest()!=source['sha256']:
            raise ValueError('PDF changed '+key)
        records[key] = public(raw,key)
    return dict(files=records,readable=summarize(records.values()),controls=summarize(controls()))


if __name__=='__main__':
    result = audit(Path('downloads'))
    (HERE/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['readable']))
    print(json.dumps(result['controls']))
    print({k:v for k,v in result['files'].items() if 'error' in v})
