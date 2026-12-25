import pytest
from services.review.compare import conflicts


@pytest.mark.parametrize("rule,policy,flag", [
    ("Allow a minimum period of 4 months", "Allow at least 5 months", False),
    ("Allow no less than 36 hours", "Allow at least 35.5 hours", True),
    ("Notify within a period of 14 days", "Notify within 14 days", False),
    ("Respond within 6 hours. Finish within 48 hours.", "Respond within 12 hours", True),
    ("Respond within 6 hours. Finish within 48 hours.", "Finish within 12 hours", False),
    ("Respond within 6 hours. Finish within 48 hours.", "Complete within 60 hours", True),
])
def test_boundary_direction_and_scope(rule, policy, flag):
    assert bool(conflicts(rule, policy)) is flag
