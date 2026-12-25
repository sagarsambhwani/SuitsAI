import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from services.review.core import Base, Document, Page


async def test_store():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine)
    async with sessions.begin() as db:
        doc = Document.create("policy", b"abc", [Page(1, "abc")])
        key = doc.id
        db.add(doc)
    async with sessions() as db:
        assert (await db.get(Document, key)).read() == [Page(1, "abc")]
    await engine.dispose()
    with pytest.raises(ValueError):
        Document.create("broken", b"abc", [Page(2, "abc")])
