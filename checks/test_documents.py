from pathlib import Path
import pytest
from benchmark.freeze import TARGETS
from strict_probe import ATM, CREDIT, matches
from services.review.documents import ingest, obligations, passages


@pytest.mark.parametrize("name,page", TARGETS)
def test_locations(name, page):
    path = Path(f"downloads/{name}.pdf")
    doc = ingest(path.name, path.read_bytes())
    terms = CREDIT if "liability" in name or page == 22 else ATM
    raw = doc.read()[page-1].text
    assert any(p.page == page and p.text == raw[p.start:p.end] and matches(p.text, terms)
               for p, _, _ in obligations(doc))


def test_lossless():
    raw = b"Section 2.1 Limits\nBalance | 7 days [1]\n[1] Unless closed."
    doc = ingest("a.txt", raw)
    assert any("[1]" in x.markers and "Unless" in x.text for x in passages(doc))
    with pytest.raises(ValueError):
        ingest("a.pdf", b"<html>error</html>")
