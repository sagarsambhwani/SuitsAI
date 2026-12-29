"""Test existing review flow. Never synthesize missing passages or change thresholds."""
import asyncio
import json
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from benchmark.phase23.ingestion import HERE, SOURCES, read, ingest, units
from services.review.models import LocalModels
from services.review.search import rank
from services.review.core import Base
from services.review.workflow import Citation, review

CASES = [
    ('19846',6,'76M.', 'third_party'),
    ('19846',7,'76Q.', 'response'),
    ('19846',7,'76R.', 'shadow_credit'),
    ('0ed79',3,'Automated Teller Machines','ATM'),
    ('0ed79',4,'Card to card transfer','card_transfer'),
    ('0ed79',4,'Point of Sale','POS'),
    ('0ed79',4,'Immediate Payment System','IMPS'),
    ('0ed79',4,'Unified Payments Interface','UPI')]
BANKS = ['774a8','461ad','2f425','9e198','80f9f','6132a']


async def run():
    engine = create_async_engine('sqlite+aiosqlite://')
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine,expire_on_commit=False)
    docs = {}
    async with session.begin() as db:
        for r in SOURCES:
            if r['id'] not in BANKS+['19846','0ed79']:
                continue
            try:
                doc = ingest(r['id']+'.pdf',read(r))
            except ValueError:
                continue
            docs[r['id']] = doc
            db.add(doc)
    client = LocalModels()
    with (HERE/'replay.jsonl').open('x') as f:
        for source,page,anchor,name in CASES:
            reg=docs[source]
            pg=reg.read()[page-1]
            assert anchor in ' '.join(pg.text.split())
            matches=[u for u in units(pg) if anchor in ' '.join(u.text.split())]
            for bank in BANKS:
                row=dict(source=source,page=page,case=name,bank=bank)
                try:
                    if bank not in docs:
                        row.update(status='policy_rejected')
                    elif len(matches)!=1:
                        row.update(status='rule_not_isolated')
                    else:
                        rule=matches[0]
                        hits=await rank(client,rule.text,docs[bank])
                        row.update(hits=[(p.page,p.start) for _,p in hits],rule_start=rule.start)
                        if not hits:
                            row.update(status='no_candidate')
                        else:
                            policy=hits[0][1]
                            pair=[Citation(d.id,d.digest,p.page,p.start,p.text)
                                  for d,p in [(reg,rule),(docs[bank],policy)]]
                            async with session.begin() as db:
                                result=await review(db,client,'test',*pair)
                            row.update(status=result['finding']['status'],reasons=result['finding']['reasons'],
                                       opinion=(result['opinion'] or {}).get('relation'))
                except Exception as exc:
                    row.update(status='error',error=type(exc).__name__)
                print(json.dumps(row),file=f,flush=True)
                print(name,bank,row['status'],flush=True)
    await engine.dispose()


if __name__=='__main__':
    asyncio.run(run())
