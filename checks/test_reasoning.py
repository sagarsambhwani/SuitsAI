import pytest
from services.review.compare import assess
from services.review.models import Opinion
from services.compliance.verification import IndependentComplianceValidator as Gate
from strict_probe import CASES
from services.review.documents import ingest
from pathlib import Path


@pytest.mark.parametrize("name,draft,expected", CASES)
def test_frozen(name, draft, expected):
    file = Path(f"downloads/{name}.pdf")
    doc = ingest(file.name, file.read_bytes())
    flags = Gate.detect_inversions([{"proposed_text": draft}], "\n".join(p.text for p in doc.read()))
    assert bool(flags) is expected


@pytest.mark.parametrize("a,b,status", [
    ("Minimum of 13.25%", "At least 13.2%", "possible_gap"),
    ("Within 3 business days", "Within 3 days", "insufficient"),
    ("Within 5 days unless exempt", "Within 5 days", "insufficient"),
    ("Within 5 days", "Within 4 days", "bounds_consistent"),
    ("Replace 6 hours with 3 hours", "Within 6 hours", "insufficient"),
    ("Within 5 days", "Within 4 days only if approved", "insufficient"),
])
def test_limits(a, b, status):
    opinion = Opinion(relation="consistent", reason="Independent test input")
    assert assess(a, b, opinion).status == status
