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
TIME = re.compile(
    r"\b(?:(?P<minimum>at least|no less than|not less than|minimum(?: period)? of)"
    r"|within|no later than|at most|not exceeding|maximum(?: period)? of)"
    r"\s+(?:(?:a |the )?period of )?" + NUMBER +
    r"\s+((?:(?:working|business|calendar) )?(?:day|month|hour|year))s?\b"
)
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
    for minimum, n, unit in TIME.findall(text):
        values.setdefault((unit, "min" if minimum else "max"), set()).add(Decimal(n))
    return values


def scoped_bound(source, proposal, key):
    """Resolve repeated units only when a unique action phrase is shared."""
    def topics(sentence):
        return set(re.findall(r"[a-z]{4,}", TIME.sub("", sentence))) - {
            "bank", "shall", "must", "from", "after", "this", "that", "with",
            "days", "hours", "months", "years", "within", "period",
        }

    subject = topics(clean(proposal))
    candidates = set()
    for sentence in re.split(r"(?<=[.!?;])\s+|\n\s*\n", source.lower()):
        if subject & topics(sentence):
            candidates.update(limits(sentence).get(key, ()))
    return next(iter(candidates)) if len(candidates) == 1 else None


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
        bound = next(iter(left[key])) if len(left[key]) == 1 else scoped_bound(rule, policy, key)
        if bound is None:
            # A value beyond every candidate is still a possible conflict.
            # In-range ambiguity never certifies a match in assess().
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
    issues = conflicts(a, b)
    if issues:
        return Finding("possible_gap", issues)
    if any(len(v) > 1 for v in [*left.values(), *right.values()]):
        return Finding("insufficient", ["Multiple bounds in one passage"])
    if opinion.relation == "conflict":
        return Finding("possible_gap", ["Model reports a conflict. Verify both quotations."])
    if opinion.relation != "consistent" or not left or left.keys() != right.keys():
        return Finding("insufficient", ["Comparable obligations not established"])
    return Finding("bounds_consistent", ["Comparable limits are no weaker. Scope needs human review."])
