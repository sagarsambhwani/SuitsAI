"""Conservative clause-level comparisons, never a bank-level verdict."""
from dataclasses import dataclass
from decimal import Decimal
import re

NUMBER = r"(\d+(?:\.\d+)?)"
PATTERNS = (
    ("transaction days", "max", r"\bt\s*\+\s*" + NUMBER + r"\b"),
    ("INR per day", "min", r"(?:₹|inr\b|rs\.?)\s*" + NUMBER + r"(?:\s*/-)?\s*(?:per|/)\s*day\b"),
    ("minimum percent", "min", r"(?:at least|minimum(?: of)?|>=|≥)\s*" + NUMBER + r"\s*%"),
    ("maximum percent", "max", r"(?:at most|maximum(?: of)?|<=|≤)\s*" + NUMBER + r"\s*%"),
)
TIME = re.compile(r"\b(?:within|no later than|at most|not exceeding|maximum(?: period)? of)\s+"
                  + NUMBER + r"\s+((?:(?:working|business|calendar) )?(?:day|month|hour|year))s?\b")
SCOPE = re.compile(r"\b(?:unless|except|excluding|exempt|provided that|subject to|only if|if|"
                   r"supersed\w*|repeal\w*|substitut\w*|amend\w*|replac\w*|not applicable|"
                   r"discretion\w*|may|should|shall not|must not|waiv\w*)\b|[*†‡]|\[\d+\]")
MANDATE = re.compile(r"\b(?:mandatory|must|shall|required)\b")
WEAK = re.compile(r"\b(?:optional|voluntary|may|should|endeavou?r)\b")


def clean(text):
    return " ".join(text.casefold().split())


def limits(text):
    values = {}
    text = clean(text)
    for unit, direction, regex in PATTERNS:
        for n in re.findall(regex, text):
            values.setdefault((unit, direction), set()).add(Decimal(n))
    for n, unit in TIME.findall(text):
        values.setdefault((unit, "max"), set()).add(Decimal(n))
    return values


def conflicts(rule, policy):
    """Report weakened like-for-like bounds. Ambiguities go to review separately."""
    left, right = limits(rule), limits(policy)
    issues = []
    if MANDATE.search(clean(rule)) and WEAK.search(clean(policy)):
        issues.append("A mandatory action is discretionary in the policy")
    for key in sorted(left.keys() & right.keys()):
        unit, kind = key
        if len(right[key]) != 1:
            continue
        proposed = next(iter(right[key]))
        bound = max(left[key]) if kind == "max" else min(left[key])
        if (proposed > bound if kind == "max" else proposed < bound):
            issues.append(f"{unit}: policy {proposed} vs {kind} {bound}")
    return issues


@dataclass(frozen=True)
class Finding:
    status: str
    reasons: list[str]


def assess(rule, policy, opinion):
    a, b = clean(rule), clean(policy)
    if not a or not b:
        return Finding("insufficient", ["Missing text"])
    if SCOPE.search(a) or SCOPE.search(b):
        return Finding("insufficient", ["Check scope, linked exceptions and version history"])
    left, right = limits(a), limits(b)
    if any(len(v) > 1 for v in [*left.values(), *right.values()]):
        return Finding("insufficient", ["Multiple bounds in one passage"])
    issues = conflicts(a, b)
    if issues:
        return Finding("possible_gap", issues)
    if opinion.relation == "conflict":
        return Finding("possible_gap", ["Model reports a conflict. Verify both quotations."])
    if opinion.relation != "consistent" or not left or left.keys() != right.keys():
        return Finding("insufficient", ["Comparable obligations not established"])
    return Finding("bounds_consistent", ["Comparable limits are no weaker. Scope needs human review."])
