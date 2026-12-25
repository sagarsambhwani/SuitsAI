"""Explicit event boundaries for policy review. Never infer equivalence from a number."""
from dataclasses import dataclass
import re

from .compare import clean, limits, SCOPE
from .documents import Passage

# Domain vocabulary, independent of document IDs, thresholds and compliance labels.
EVENTS = {
    "ATM withdrawal": r"\b(?:atms?|automated teller machines?)\b",
    "Card transfer": r"\bcard[ -]+to[ -]+card\b",
    "Merchant purchase": r"\b(?:point of sale|pos|card present)\b",
    "Remote purchase": r"\b(?:card not present|cnp|e-?commerce)\b",
    "Provisional credit": r"\b(?:shadow (?:credit|reversal)|provisional credit)\b",
    "Debit verification": r"\bverification (?:of (?:the )?(?:entry|debit)|involves)\b",
    "IMPS": r"\b(?:imps|immediate payment system)\b",
    "UPI": r"\b(?:upi|unified payments interface)\b",
    "Fee refund": r"\b(?:refund(?:ing|ed|s)? (?:the )?fees?|fee refunds?)\b",
}

# Page offsets always refer to unmodified extraction text. Numbered table rows
# may have a standalone number, a letter prefix or a compound section number.
START = re.compile(
    r"(?m)^[ \t]*(?:\d+(?:\.\d+)*[.)]?[ \t]+(?=[A-Z])"
    r"|\d+[ \t]*\r?\n(?=\s*[A-Z][a-z])"
    r"|\d*[a-z][.)]?[ \t]+(?=\s*[A-Z])"
    r"|(?:Section|Article|Clause) +\d)"
)
EXCEPTION = re.compile(r"\b(?:except|unless|provided that|subject to|as per above|excluding|"
                       r"notwithstanding|supersed\w*|amend\w*|substitut\w*)\b|[*†‡]|\[\d+\]", re.I)


@dataclass(frozen=True)
class Profile:
    events: list[str]
    bounds: list[str]
    qualifications: list[str]
    actions: list[str]
    triggers: list[str]


def describe(text):
    value = clean(text)
    events = [name for name, pattern in EVENTS.items() if re.search(pattern, value)]
    bounds = [f"{kind} {n} {unit}" for (unit, kind), values in limits(value).items()
              for n in sorted(values)]
    flags = list(dict.fromkeys(m.group() for m in EXCEPTION.finditer(value)))
    actions = re.findall(r"\b(?:revers(?:al|e|ed)|compensat(?:ion|e)|credit|refund|"
                         r"reimburse|notify|report|resolve|pay|retain|verify|disclose)\b", value)
    triggers = []
    if re.search(r"\bcash (?:was |is )?not dispensed\b", value):
        triggers.append("Cash not dispensed")
    if re.search(r"\b(?:account|card) (?:was |is )?debited\b", value):
        triggers.append("Account or card debited")
    if re.search(r"\b(?:from (?:the )?(?:date of )?(?:such )?(?:notification|reporting)|on being notified)\b", value):
        triggers.append("Notification or reporting")
    return Profile(events, bounds, flags, list(dict.fromkeys(actions)), triggers)


def mismatch(rule, policy):
    left, right = describe(rule), describe(policy)
    if len(left.events) > 1 or len(right.events) > 1:
        return "Multiple events selected. Choose one complete row or clause on each side."
    if left.events != right.events:
        return "The excerpts do not establish the same event. Select the corresponding policy clause."
    if left.qualifications or right.qualifications:
        return "Resolve the referenced conditions, exclusions or amendments before comparing."
    if set(left.triggers) != set(right.triggers):
        return "The triggering conditions differ or are missing. Confirm the event on both sides."
    if left.actions and right.actions and not set(left.actions) & set(right.actions):
        return "The required actions differ. Check both clauses before comparing."
    if not left.events:
        def subjects(text):
            return set(re.findall(r"[a-z]{3,}", clean(text))) - {
                "the", "bank", "must", "shall", "within", "days", "day", "working", "hours",
                "calendar", "business", "months", "years", "least", "most", "per", "inr",
            }
        a, b = subjects(rule), subjects(policy)
        if (a or b) and not a.intersection(b):
            return "No shared subject identified. Select evidence for the same obligation."
    return None


def shared_bounds(rule, policy):
    """Show reproducible observations separately from the model's interpretation."""
    left, right = describe(rule), describe(policy)
    if len(left.events) != 1 or mismatch(rule, policy):
        return []
    return [value for value in left.bounds if value in right.bounds]


def units(page):
    """Never append the next numbered row to a candidate to fill a token budget."""
    text = page.text
    starts = sorted({0, *(m.start() for m in START.finditer(text)), len(text)})
    pending = None
    for a, b in zip(starts, starts[1:]):
        part = text[a:b].strip()
        if not part:
            continue
        # Carry a short row title into its first lettered subrow only.
        if re.match(r"^\d+\s+[A-Z]", part) and len(part) < 110 and not (
            limits(part) or SCOPE.search(clean(part)) or re.search(r"\b(?:shall|must)\b", part, re.I)
        ):
            if re.match(r"^\s*\d*[a-z][.)]?\s+[A-Z]", text[b:]):
                pending = a
                continue
        if pending is not None and re.match(r"^\d*[a-z][.)]?\s+[A-Z]", part):
            a = pending
        pending = None
        body = text[a:b].strip()
        start = text.index(body, a, b)
        if 0 < len(body) <= 1400:
            yield Passage(page.number, start, start + len(body), body,
                          body.splitlines()[0][:130], tuple(describe(body).qualifications))


def candidates(doc, rule):
    target = describe(rule)
    if len(target.events) > 1:
        return
    for page in doc.read():
        for span in units(page):
            profile = describe(span.text)
            if target.events != profile.events:
                continue
            if not profile.bounds and not profile.actions:
                continue
            yield span
