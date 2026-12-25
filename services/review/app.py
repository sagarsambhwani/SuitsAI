"""Loopback-only review API. No legacy demo or publication routes."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
import hmac
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .core import Base, Document, Event
from .documents import ingest, MAX_BYTES
from .models import DeliberateModels, LocalModels
from .search import rank
from .scope import describe, units
from .workflow import Citation, decide, review

STATIC = Path(__file__).parent / "static"


class Search(BaseModel):
    rule: Citation
    policy: str


class Comparison(BaseModel):
    rule: Citation
    policy: Citation


class Decision(BaseModel):
    decision: str
    comment: str = Field(min_length=1, max_length=1000)


def create_app():
    engine = create_async_engine(os.getenv("REVIEW_DATABASE", "sqlite+aiosqlite:///./review.db"))
    session = async_sessionmaker(engine, expire_on_commit=False)
    models = DeliberateModels() if os.getenv("REVIEW_LFM_TRIAL") == "1" else LocalModels()
    lock = asyncio.Lock()
    keys = {role: os.environ.get("REVIEW_" + role.upper(), "") for role in ("analyst", "checker")}
    if any(not key.isascii() or len(key) < 24 for key in keys.values()) or len(set(keys.values())) != 2:
        raise RuntimeError("Supply two distinct private REVIEW_ANALYST and REVIEW_CHECKER keys")

    @asynccontextmanager
    async def lifetime(app):
        async with engine.begin() as con:
            await con.run_sync(Base.metadata.create_all)
        yield
        await engine.dispose()

    app = FastAPI(lifespan=lifetime, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'"})
        return response

    def identity(authorization: str = Header("")):
        for role, key in keys.items():
            if hmac.compare_digest(authorization.encode(), ("Bearer " + key).encode()):
                return role
        raise HTTPException(401, "Invalid review key")

    def require(role):
        def check(actor=Depends(identity)):
            if role != actor:
                raise HTTPException(403, "Requires " + role)
            return actor
        return Depends(check)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid input, evidence or model response"}, 422)

    @app.exception_handler(IntegrityError)
    async def duplicate(request, exc):
        return JSONResponse({"detail": "Decision already recorded"}, 409)

    @app.exception_handler(httpx.HTTPError)
    async def offline(request, exc):
        return JSONResponse({"detail": "Local model unavailable. No finding recorded."}, 503)

    @app.get("/")
    async def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/session")
    async def dashboard(actor=Depends(identity)):
        async with session() as db:
            rows = (await db.execute(select(Document.id, Document.name))).all()
            events = (await db.scalars(select(Event.run).where(Event.sequence == 0)
                                       .order_by(Event.id.desc()).limit(100))).all()
            return dict(role=actor, documents=[dict(id=k, name=n) for k, n in rows], runs=events)

    @app.post("/documents")
    async def upload(request: Request, actor=require("analyst")):
        raw = bytearray()
        async for chunk in request.stream():
            if len(chunk) + len(raw) > MAX_BYTES:
                raise HTTPException(413, "File exceeds 8 MB")
            raw.extend(chunk)
        name = request.query_params.get("name", "")[:180]
        try:
            doc = await asyncio.to_thread(ingest, name, bytes(raw))
        except Exception as exc:
            raise HTTPException(422, "Cannot read all pages of this document") from exc
        async with session.begin() as db:
            db.add(doc)
        return dict(id=doc.id, pages=len(doc.read()), digest=doc.digest)

    @app.get("/documents/{key}")
    async def document(key: str, actor=Depends(identity)):
        async with session() as db:
            doc = await db.get(Document, key)
            if not doc:
                raise HTTPException(404)
            pages = doc.read()
            choices = []
            for page in pages:
                for p in units(page):
                    profile = describe(p.text)
                    if len(profile.events) == 1 and (profile.actions or profile.bounds):
                        choices.append(dict(page=p.page, start=p.start, end=p.end,
                                            event=profile.events[0], bounds=profile.bounds))
            return dict(name=doc.name, id=key, digest=doc.digest, pages=pages, choices=choices)

    @app.post("/search")
    async def search(body: Search, actor=require("analyst")):
        async with lock, session() as db:
            body.rule.verify(await db.get(Document, body.rule.document))
            policy = await db.get(Document, body.policy)
            if not policy or len(body.rule.text) > 1400:
                raise HTTPException(422, "Select a policy and a shorter rule")
            hits = await rank(models, body.rule.text, policy)
            return [asdict(Citation(policy.id, policy.digest, p.page, p.start, p.text)) for _, p in hits]

    @app.post("/reviews")
    async def compare(body: Comparison, actor=require("analyst")):
        async with lock, session.begin() as db:
            return await review(db, models, actor, body.rule, body.policy)

    @app.get("/reviews/{run}")
    async def history(run: str, actor=Depends(identity)):
        async with session() as db:
            return await Event.history(db, run)

    @app.post("/reviews/{run}")
    async def decision(run: str, body: Decision, actor=require("checker")):
        async with session.begin() as db:
            return await decide(db, actor, run, body.decision, body.comment)

    app.mount("/static", StaticFiles(directory=STATIC))
    return app
