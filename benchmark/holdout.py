"""Held-out challenge for the numeric guard alone. No LLM or bank verdict implied."""
import json
from collections import Counter
from services.review.compare import conflicts

# First two pairs paraphrase the timing clauses of RBI Master Directions id=13140.
# Other comparisons are synthetic, including non-equivalent topics and ambiguity.
CASES = [
    ("Before changing service charges give at least 30 days of notice.",
     "Before changing service charges give at least 10 days of notice.", True),
    ("Return original property documents within a period of 30 days after repayment.",
     "Return original property documents within 45 days after repayment.", True),
    ("Resolve complaints within 8 hours.", "Resolve complaints within 7 hours.", False),
    ("Resolve complaints within 8 hours.", "Resolve complaints within 10 hours.", True),
    ("Reserve at least 11.75%.", "Reserve at least 11.74%.", True),
    ("Reserve at least 11.75%.", "Reserve at least 12%.", False),
    ("Annual rate at most 7%.", "Annual rate at most 7.01%.", True),
    ("Pay INR 280 per day.", "Pay INR 300 per day.", False),
    ("Pay INR 280 per day.", "Pay INR 200 per day.", True),
    ("Resolve within 8 hours. Archive within 60 hours.", "Resolve within 24 hours.", True),
    ("Refunds must be issued within 7 days.", "Refunds may be issued within 7 days.", True),
    ("Pay within 9 working days.", "Pay within 9 working days.", False),
]


def report():
    counts = Counter(tp=0, tn=0, fp=0, fn=0)
    missed = []
    for n, (rule, policy, expected) in enumerate(CASES, 1):
        actual = bool(conflicts(rule, policy))
        counts[("t" if actual == expected else "f") + ("p" if actual else "n")] += 1
        if actual != expected:
            missed.append(n)
    return dict(counts, errors=missed, abstentions=0, cases=len(CASES))


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["errors"])))
