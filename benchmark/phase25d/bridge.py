"""Controlled positive round trip with actual layout, extraction and review classes."""
from io import BytesIO
import json
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from services.citations import Verifier, propose
from services.extraction import extract_pdf
from services.review.documents import ingest
from services.structure import reconstruct


def smoke():
    stream = BytesIO()
    doc = Canvas(stream, invariant=True)
    doc.drawString(60, 700, "The parcel must arrive within 12 working days.")
    doc.showPage()
    doc.save()
    raw = stream.getvalue()
    report = extract_pdf(raw, readers=("pypdf", "pymupdf", "docling"), layout_roles=True)
    index = reconstruct(report)
    body = report["pages"][0]["outputs"]["pypdf"]["text"]
    proposal = propose(index, [("1:pypdf:0", 0, len(body.rstrip()))])
    verifier = Verifier(raw, index, replay_models=True)
    outcome = verifier.verify_bundle(proposal)
    result = dict(source=index["source"], versions=index["versions"], status=outcome["status"],
                  blockers=outcome["blockers"], delivered=False)
    target = ingest("control.pdf", raw)
    if not result["blockers"]:
        citation = verifier.as_citation(proposal, target)
        citation.verify(target)
        if citation.text != "The parcel must arrive within 12 working days.":
            raise ValueError("Control changed")
        result["delivered"] = True
    return result


if __name__ == "__main__":
    result = smoke()
    print(result)
    path = Path(__file__).with_name("bridge.json")
    if path.exists():
        if json.loads(path.read_bytes()) != result:
            raise ValueError("Bridge result differs")
    else:
        with path.open("x", encoding="utf8") as f:
            print(json.dumps(result, indent=2), file=f)
    raise SystemExit(0 if result["delivered"] else 1)
