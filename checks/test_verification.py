from dataclasses import replace
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from services.review.core import Base, Event
from services.review.documents import ingest
from services.review.workflow import Citation, review, decide
from services.review.models import Opinion


class TestInput:
    model = "fixture"

    async def compare(self, a, b):
        return Opinion(relation="consistent", reason="Unit test only")


async def test_review():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine)
    async with sessions.begin() as db:
        docs = [ingest("source.txt", t) for t in (b"Within 2 days", b"Within 3 days", b"No data")]
        db.add_all(docs)
        await db.flush()
        a, b, c = [Citation(d.id, d.digest, 1, 0, d.read()[0].text) for d in docs]
        for forged in (replace(a, text="Within 7 days"), replace(a, page=2), replace(a, start=-1),
                       replace(a, digest="bad")):
            with pytest.raises(ValueError):
                await review(db, TestInput(), "author", forged, b)
        run = (await review(db, TestInput(), "author", a, b))["run"]
        with pytest.raises(PermissionError):
            await decide(db, "author", run, "accept", "self")
        await decide(db, "checker", run, "accept", "verified gap")
        with pytest.raises(ValueError):
            await decide(db, "checker", run, "reject", "again")
        assert len(await Event.history(db, run)) == 2
        unclear = (await review(db, TestInput(), "author", a, c))["run"]
        with pytest.raises(ValueError):
            await decide(db, "checker", unclear, "accept", "test")
        docs[0].raw = b"altered"
        with pytest.raises(ValueError):
            await decide(db, "checker", unclear, "reject", "test")
    await engine.dispose()
