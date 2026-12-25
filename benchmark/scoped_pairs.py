"""Replay the same public PDFs with source rows isolated before policy search."""
import asyncio
import json
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from benchmark.freeze import manifest
from benchmark.pairs import cite
from services.review.core import Base
from services.review.documents import ingest
from services.review.models import LocalModels
from services.review.scope import describe, units
from services.review.search import rank
from services.review.workflow import review
from strict_probe import ATM, CREDIT, matches


async def run():
    manifest()
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    docs = {}
    for name in ("union", "indusind", "rbi-atm", "rbi-liability"):
        path = Path("downloads", name + ".pdf")
        docs[name] = ingest(path.name, path.read_bytes())
    async with factory.begin() as db:
        db.add_all(docs.values())
    models = LocalModels()
    for name, page, terms in (("rbi-atm", 4, ATM), ("rbi-liability", 5, CREDIT)):
        reg = docs[name]
        rule = next(p for p in units(reg.read()[page-1]) if matches(p.text, terms))
        for bank in ("union", "indusind"):
            result = dict(source=name, page=page, start=rule.start, bank=bank,
                          event=describe(rule.text).events, status="insufficient")
            hits = await rank(models, rule.text, docs[bank])
            result["retrieved"] = [p.page for _, p in hits]
            if hits:
                policy = hits[0][1]
                result["policy_start"] = policy.start
                result["terms_in_first"] = matches(policy.text, terms)
                async with factory.begin() as db:
                    item = await review(db, models, "benchmark", cite(reg, rule), cite(docs[bank], policy))
                result.update(status=item["finding"]["status"], reasons=item["finding"]["reasons"],
                              shared_bounds=item["shared_bounds"],
                              opinion=item["opinion"]["relation"] if item["opinion"] else None)
            else:
                result.update(terms_in_first=False, reasons=["No matching event candidate"])
            print(json.dumps(result), flush=True)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
