from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.review.core import Base, Page
from services.review.documents import ingest
from services.review.scope import describe, mismatch, units, shared_bounds
from services.review.search import rank
from services.review.workflow import Citation, review, decide


@pytest.mark.parametrize("source,number", [("rbi-atm", 4), ("union", 14), ("indusind", 14)])
def test_distinct_payment_rows(source, number):
    file = Path("downloads", source + ".pdf")
    page = ingest(file.name, file.read_bytes()).read()[number-1]
    rows = list(units(page))
    atm = next(x for x in rows if "cash not" in " ".join(x.text.split()).lower())
    assert page.text[atm.start:atm.end] == atm.text
    profile = describe(atm.text)
    assert profile.events == ["ATM withdrawal"]
    assert set(profile.bounds) == {"max 5 transaction days", "min 100 INR per day"}
    assert any(describe(row.text).events == ["Merchant purchase"] for row in rows)
    assert all(a.end <= b.start for a, b in zip(rows, rows[1:]))


def test_independent_amounts_and_new_order():
    text = "3a Point of Sale\nPay INR 72 per day beyond T+3 days.\n3b Card to card transfer\nReverse by T+8 days."
    first, second = list(units(Page(1, text)))
    assert describe(first.text).bounds == ["max 3 transaction days", "min 72 INR per day"]
    assert describe(second.text).bounds == ["max 8 transaction days"]
    assert mismatch(text, first.text)
    assert mismatch(first.text, second.text)
    assert mismatch(first.text, first.text + " unless exempt")
    assert mismatch("Shadow credit within 7 days", "Verification of the entry within 7 days")
    assert not mismatch("Provisional credit within 6 days", "Shadow credit within 9 days")


def test_same_numbers_do_not_override_trigger():
    rule = "ATM account debited but cash not dispensed. Reverse by T+2 days."
    assert shared_bounds(rule, "ATM deposit receipt. Reverse by T+2 days.") == []
    assert shared_bounds(rule, rule.replace("T+2", "T + 2")) == ["max 2 transaction days"]
    assert shared_bounds(rule, rule.replace("T+2", "T+3")) == []


async def test_no_model_or_approval_for_wrong_event():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine)
    async with factory.begin() as db:
        docs = [ingest("input.txt", text) for text in
                (b"Card to card transfers within 1 day", b"Point of Sale reversal within 5 days")]
        db.add_all(docs)
        await db.flush()
        rule, policy = [Citation(d.id, d.digest, 1, 0, d.read()[0].text) for d in docs]
        # A model-free object deliberately has neither embed nor compare.
        assert await rank(object(), rule.text, docs[1]) == []
        result = await review(db, object(), "author", rule, policy)
        assert result["model"] is None and result["opinion"] is None
        assert result["finding"]["status"] == "insufficient"
        with pytest.raises(ValueError):
            await decide(db, "checker", result["run"], "accept", "invalid")
        await decide(db, "checker", result["run"], "reject", "different events")
    await engine.dispose()
