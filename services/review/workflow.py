"""An analyst selects a source span, then a second person reviews the evidence."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from .core import Document, Event
from .documents import ingest
from .compare import assess, Finding
from .models import Opinion
from .scope import describe, mismatch, shared_bounds


@dataclass(frozen=True)
class Citation:
    document: str
    digest: str
    page: int
    start: int
    text: str

    def verify(self, doc):
        if doc is None or doc.id != self.document or self.digest != sha256(doc.raw).hexdigest():
            raise ValueError("Source identity changed")
        pages = ingest(doc.name, doc.raw).read()
        if not 1 <= self.page <= len(pages) or self.start < 0 or not self.text.strip():
            raise ValueError("Invalid citation coordinates")
        if pages[self.page-1].text[self.start:self.start + len(self.text)] != self.text:
            raise ValueError("Quotation is not at the cited location")


def event(run, sequence, actor, **fields):
    payload = dict(run=run, actor=actor, time=datetime.now(timezone.utc).isoformat(), **fields)
    return Event(run=run, sequence=sequence, payload=json.dumps(payload, ensure_ascii=False))


async def validate(db, rule, policy):
    if rule.digest == policy.digest:
        raise ValueError("Select distinct documents")
    for citation in (rule, policy):
        citation.verify(await db.get(Document, citation.document))


def evaluate(rule, policy, opinion):
    problem = mismatch(rule.text, policy.text)
    if problem:
        return Finding("insufficient", [problem])
    if opinion is None:
        raise ValueError("Missing model opinion")
    return assess(rule.text, policy.text, opinion)


async def review(db, models, actor, rule, policy):
    await validate(db, rule, policy)
    opinion = None
    if not mismatch(rule.text, policy.text):
        opinion = await models.compare(rule.text, policy.text)
    finding = evaluate(rule, policy, opinion)
    row = event(uuid4().hex, 0, actor, status="pending", rule=asdict(rule),
                policy=asdict(policy), finding=asdict(finding),
                scope=[asdict(describe(c.text)) for c in (rule, policy)],
                shared_bounds=shared_bounds(rule.text, policy.text),
                opinion=opinion.model_dump() if opinion else None,
                model=models.model if opinion else None)
    db.add(row)
    await db.flush()
    return json.loads(row.payload)


async def decide(db, actor, run, decision, comment):
    events = await Event.history(db, run)
    if len(events) != 1 or decision not in ("accept", "reject") or not comment.strip():
        raise ValueError("Expected a pending review and documented decision")
    first = events[0]
    if first["actor"] == actor:
        raise PermissionError("A second reviewer is required")
    rule, policy = Citation(**first["rule"]), Citation(**first["policy"])
    await validate(db, rule, policy)
    opinion = Opinion(**first["opinion"]) if first["opinion"] else None
    finding = evaluate(rule, policy, opinion)
    if asdict(finding) != first["finding"]:
        raise ValueError("Finding changed since review")
    if "scope" in first and (
        first["scope"] != [asdict(describe(c.text)) for c in (rule, policy)]
        or first["shared_bounds"] != shared_bounds(rule.text, policy.text)
    ):
        raise ValueError("Evidence interpretation changed since review")
    if decision == "accept" and finding.status == "insufficient":
        raise ValueError("Insufficient evidence cannot be approved")
    row = event(run, 1, actor, status=decision, comment=comment)
    db.add(row)
    await db.flush()
    return json.loads(row.payload)
