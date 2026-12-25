"""Select known regulatory locations. Search the entire policy without supplying its answer."""
import asyncio
import json
from pathlib import Path
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from benchmark.freeze import manifest
from services.review.core import Base
from services.review.documents import ingest, passages
from services.review.models import LocalModels
from services.review.search import rank
from services.review.workflow import Citation, review
from strict_probe import ATM, CREDIT, matches


def cite(doc, p):
    return Citation(doc.id, doc.digest, p.page, p.start, p.text)


async def main():
    manifest()
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    models = LocalModels()
    docs = {}
    for name in ["union", "indusind", "rbi-atm", "rbi-liability"]:
        path = Path(f"downloads/{name}.pdf")
        docs[name] = ingest(path.name, path.read_bytes())
    async with sessions.begin() as db:
        db.add_all(docs.values())
    tasks = []
    for name, page, terms in [("rbi-atm", 4, ATM), ("rbi-liability", 5, CREDIT)]:
        reg = docs[name]
        rule = next(p for p in passages(reg) if p.page == page and matches(p.text, terms))
        for bank in ["union", "indusind"]:
            record = {"source": name, "bank": bank, "page": page}
            try:
                hits = await rank(models, rule.text, docs[bank])
                record["retrieved"] = [p.page for _, p in hits]
                record["terms_in_first"] = matches(hits[0][1].text, terms)
                tasks.append((record, cite(reg, rule), cite(docs[bank], hits[0][1])))
            except Exception as exc:
                print(json.dumps(dict(record, failure=type(exc).__name__)), flush=True)
    for record, a, b in tasks:
        try:
            async with sessions.begin() as db:
                run = await review(db, models, "benchmark", a, b)
                record.update(status=run["finding"]["status"], model=run["opinion"]["relation"],
                              starts=[a.start, b.start])
        except Exception as exc:
            record["failure"] = type(exc).__name__
        print(json.dumps(record), flush=True)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
