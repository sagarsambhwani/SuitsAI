"""Local ObliQA corpus index. This module reads no evaluation questions."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import numpy as np

from services.review.models import LocalModels

ROOT = Path("downloads/obli")
CACHE = Path("downloads/obli-index")
REV = "c1b2c3c04aee1f6ce75f76106ce13af672d48e02"


def corpus():
    def git(*args):
        return subprocess.check_output(["git", "-C", ROOT, *args]).strip()

    if git("rev-parse", "HEAD").decode() != REV or git("status", "--porcelain"):
        raise ValueError("Expected clean pinned ObliQA checkout")
    rows = []
    for i in range(1, 41):
        rows.extend(json.loads((ROOT / "StructuredRegulatoryDocuments" / f"{i}.json").read_bytes()))
    if len(rows) != 13732 or len({r["ID"] for r in rows}) != len(rows):
        raise ValueError("Invalid corpus")
    return rows


def chunks(text):
    return [text[i:i+1200] for i in range(0, len(text), 1200)]


async def model_digest(client):
    import httpx
    async with httpx.AsyncClient(timeout=120, trust_env=False) as session:
        tags = (await session.get(client.url + "tags")).json()["models"]
    return next(m["digest"] for m in tags if m["name"] == client.embedder)


async def build():
    client = LocalModels()
    model = await model_digest(client)
    print(model, flush=True)
    texts = list(dict.fromkeys(r["Passage"] for r in corpus() if r["Passage"].strip()))
    parts = [piece for t in texts for piece in chunks(t)]
    CACHE.mkdir(exist_ok=True)
    key = sha256(json.dumps([model, parts]).encode()).hexdigest()
    start = time.perf_counter()
    arrays = []
    for i in range(0, len(parts), 256):
        path = CACHE / f"{key}-{i}.npy"
        if not path.exists():
            batch = ["search_document: " + s for s in parts[i:i+256]]
            np.save(path, np.array(await client.embed(batch), dtype=np.float32))
        arrays.append(np.load(path))
        print(i, len(parts), round(time.perf_counter()-start, 1), flush=True)
    vectors = np.concatenate(arrays)
    if len(vectors) != len(parts):
        raise ValueError("Incomplete index")
    offsets = np.cumsum([0]+[len(chunks(t)) for t in texts])
    pooled = np.add.reduceat(vectors, offsets[:-1], axis=0)
    pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
    np.savez(CACHE/"index.npz", model=model, key=key, vectors=pooled)


if __name__ == "__main__":
    asyncio.run(build())
