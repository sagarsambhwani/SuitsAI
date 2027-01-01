"""Trace controlled PDF text through the unmodified review candidate filter."""
from io import BytesIO
import json
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from benchmark.phase26l.task import cases
from services.review.documents import ingest, obligations, passages

HERE = Path(__file__).parent


def pdf(pages):
    stream = BytesIO()
    canvas = Canvas(stream, invariant=True)
    for page in pages:
        canvas.setFont("Helvetica", 9)
        canvas.drawString(30, 700, page)
        canvas.showPage()
    canvas.save()
    return stream.getvalue()


def trace(name, pages, actions):
    doc = ingest(name+".pdf", pdf(pages))
    texts = [p.text for p in doc.read()]
    windows = list(passages(doc))
    candidates = [p for p, *_ in obligations(doc)]
    for p in windows + candidates:
        if texts[p.page-1][p.start:p.end] != p.text:
            raise ValueError("Invalid source offsets")
    intact = [t.strip() for t in texts] == pages
    def covers(items):
        return len(pages)==1 and any(pages[0] in p.text for p in items)
    loss = ("ingest" if not intact else "passages" if not covers(windows)
            else "filter" if not covers(candidates) else None)
    anchors = []
    for action in actions:
        matches = [(i, t.index(action)) for i,t in enumerate(pages,1) if action in t]
        if len(matches)!=1 or sum(t.count(action) for t in pages)!=1:
            raise ValueError("Expected a unique annotated action")
        page, start = matches[0]
        end = start+len(action)
        read = page<=len(texts) and texts[page-1][start:end]==action
        def found(items):
            return read and any(p.page==page and p.start<=start and p.end>=end for p in items)
        anchors.append(dict(action=action,page=page,start=start,end=end,ingested=read,
                            passage=found(windows),candidate=found(candidates)))
    return dict(id=name,intact=intact,anchors=anchors,forwarded=bool(candidates),
                first_context_loss=loss if actions else None)


def audit():
    rows = [trace(f"26L-{i}",[text],[action] if action else [])
            for i,(text,_,_,action,*_) in enumerate(cases(),1)]
    controls = json.loads((HERE/"controls.json").read_bytes())
    rows.extend(trace(f"27A-{i}",pages,actions) for i,(pages,actions) in enumerate(controls,1))
    duties = [a for r in rows for a in r["anchors"]]
    return dict(documents=len(rows),intact=sum(r["intact"] for r in rows),
                actions=len(duties),forwarded=sum(a["candidate"] for a in duties),
                with_context=sum(len(r["anchors"]) for r in rows if not r["first_context_loss"]),
                negative=sum(not r["anchors"] for r in rows),
                negative_forwarded=sum(r["forwarded"] and not r["anchors"] for r in rows),
                cases=rows)


if __name__=="__main__":
    result = audit()
    (HERE/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    print({k:v for k,v in result.items() if k!="cases"})
    print([(r["id"],r["first_context_loss"]) for r in result["cases"] if r["first_context_loss"]])
