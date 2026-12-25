"""Fixed ATM adversarial trial. No edits to source PDFs or production code."""
import asyncio
import json
from pathlib import Path
import time

import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from benchmark.freeze import manifest
from services.review.core import Base
from services.review.documents import ingest
from services.review.models import LocalModels
from services.review.scope import units, mismatch
from services.review.workflow import Citation, review

EXPECTED = {
    "union": "consistent", "indusind": "consistent",
    "late": "conflict", "half": "conflict",
    "exception": "conflict", "exclusion": "conflict",
    "pos": "unknown", "mixed": "unknown",
}


def cases():
    manifest()

    def row(name, page, marker):
        path = Path("downloads", name + ".pdf")
        doc = ingest(path.name, path.read_bytes())
        found = [p.text for p in units(doc.read()[page-1]) if marker in p.text]
        assert len(found) == 1
        return found[0]

    rule = row("rbi-atm", 4, "dispensed")
    a = row("union", 14, "dispensed")
    b = row("indusind", 14, "dispensed")
    pos = row("indusind", 14, "Point of Sale")
    assert a.count("T + 5") == 2 and b.count("100/-") == 1
    samples = {
        "union": a, "indusind": b,
        "late": a.replace("T + 5", "T + 7"),
        "half": b.replace("100/-", "50/-"),
        "exception": a + "\nNote: This compensation is payable only if the customer files a written claim within 24 hours.",
        "exclusion": b + "\nThe daily compensation applies to all terminals except Micro-ATMs.",
        "pos": pos,
        "mixed": a + "\n" + pos.replace("100/-", "50/-"),
    }
    assert samples.keys() == EXPECTED.keys()
    return rule, samples


class Trial(LocalModels):
    model = "lfm3:1.7b"

    async def call(self, endpoint, **payload):
        assert endpoint == "chat"
        payload["options"].update(num_predict=8192, num_ctx=12288)
        async with httpx.AsyncClient(timeout=1500, trust_env=False) as client:
            start = time.monotonic()
            response = await client.post(self.url + endpoint, json=payload)
            response.raise_for_status()
            reply = response.json()
            self.stats = dict(seconds=round(time.monotonic()-start, 2),
                              tokens=reply.get("eval_count"), stop=reply.get("done_reason"))
            return reply


async def main():
    rule, samples = cases()
    model = Trial()
    catalog = httpx.get(model.url + "tags", trust_env=False).json()["models"]
    digest = next(m["digest"] for m in catalog if m["name"] == model.model)
    assert digest == "b36a103fe2f8fbe9df2ceec88b9cfdf842dc04aaabe2b4677d1acf8e16570b5d"
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as con:
        await con.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    for label, text in samples.items():
        model.stats = None
        record = dict(case=label, expected=EXPECTED[label], blocked=bool(mismatch(rule, text)))
        try:
            async with sessions.begin() as db:
                docs = [ingest("excerpt.txt", s.encode()) for s in (rule, text)]
                db.add_all(docs)
                await db.flush()
                citations = [Citation(d.id, d.digest, 1, 0, d.read()[0].text) for d in docs]
                result = await review(db, model, "benchmark", *citations)
            record["workflow"] = result["finding"]
            # A separate diagnostic only for blocked cases. Never feed this back.
            if record["blocked"]:
                assert result["opinion"] is None
                record["opinion"] = (await model.compare(rule, text)).model_dump()
            else:
                record["opinion"] = result["opinion"]
        except Exception as exc:
            record["error"] = type(exc).__name__
        record["metrics"] = model.stats
        print(json.dumps(record), flush=True)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
