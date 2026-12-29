"""Read-only probes against production ingestion and search segmentation."""
import hashlib
import json
from pathlib import Path
import re
from collections import Counter

import pymupdf
from services.review.documents import ingest
from services.review.scope import units

HERE = Path(__file__).parent
SOURCES = json.loads((HERE/'sources.json').read_text())


def read(r):
    f = hashlib.sha256(r['url'].encode()).hexdigest()[:12]
    data = Path('downloads/docs',f+'.pdf').read_bytes()
    if hashlib.sha256(data).hexdigest()!=r['sha256']:
        raise ValueError("File mismatch")
    return data


def words(text):
    return Counter(re.findall(r'\w+',text.casefold()))


def audit(r):
    data = read(r)
    result = dict(id=r['id'],group=r['group'],pages=r['pages'],accepted=False)
    with pymupdf.open(stream=data,filetype='pdf') as second:
        reference = [p.get_text() for p in second]
    result['reference_blank'] = [i for i,t in enumerate(reference,1) if not t.strip()]
    try:
        doc = ingest(r['id']+'.pdf',data)
    except Exception as exc:
        result['reason'] = str(exc) if isinstance(exc,ValueError) else type(exc).__name__
        return result
    pages = doc.read()
    if len(reference)!=len(pages):
        raise ValueError("Page count mismatch")
    result.update(accepted=True,details=[])
    for page,ref in zip(pages,reference):
        text = page.text
        pieces = list(units(page))
        mask = bytearray(len(text))
        for p in pieces:
            if text[p.start:p.end]!=p.text:
                raise ValueError("Broken offsets")
            mask[p.start:p.end]=b'\1'*(p.end-p.start)
        a,b=words(ref),words(text)
        result['details'].append(dict(page=page.number,units=len(pieces),
            chars=sum(not c.isspace() for c in text),
            exposed=sum(not c.isspace() and bool(mark) for c,mark in zip(text,mask)),
            ref_words=sum(a.values()),extracted_words=sum(b.values()),shared=sum((a&b).values())))
    return result


if __name__=='__main__':
    with (HERE/'ingestion.jsonl').open('x') as f:
        for source in SOURCES:
            row=audit(source)
            print(json.dumps(row),file=f,flush=True)
            print(row['id'],row['accepted'],flush=True)
