"""Single-user evidence store. No graph, queue or model connection on import."""
from dataclasses import dataclass
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import Column, Integer, LargeBinary, String, Text, UniqueConstraint, select
from sqlalchemy.orm import declarative_base

Base = declarative_base()


@dataclass(frozen=True)
class Page:
    number: int
    text: str


class Document(Base):
    __tablename__ = "review_documents"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    raw = Column(LargeBinary, nullable=False)
    digest = Column(String, nullable=False)
    pages = Column(Text, nullable=False)

    @classmethod
    def create(cls, name, raw, pages):
        if not raw or not pages or any(not p.text.strip() for p in pages):
            raise ValueError("Missing source or unreadable page")
        if [p.number for p in pages] != list(range(1, len(pages) + 1)):
            raise ValueError("Incomplete page sequence")
        return cls(id=uuid4().hex, name=name, raw=raw, digest=sha256(raw).hexdigest(),
                   pages=json.dumps([p.text for p in pages], ensure_ascii=False))

    def read(self):
        return [Page(i, text) for i, text in enumerate(json.loads(self.pages), 1)]


class Event(Base):
    __tablename__ = "review_events"
    __table_args__ = (UniqueConstraint("run", "sequence"),)
    id = Column(Integer, primary_key=True)
    run = Column(String, nullable=False)
    sequence = Column(Integer, nullable=False)
    payload = Column(Text, nullable=False)

    @classmethod
    async def history(cls, db, run):
        rows = await db.scalars(select(cls).where(cls.run == run).order_by(cls.sequence))
        return [json.loads(row.payload) for row in rows]
