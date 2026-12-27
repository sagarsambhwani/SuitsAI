"""Frozen three-arm retrieval comparison, with separate scoring."""
import asyncio
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import log
from pathlib import Path
import re
from time import perf_counter

import numpy as np

from benchmark.obli_index import CACHE, ROOT, LocalModels, chunks, corpus, model_digest

MODEL = "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"
OUT = Path("benchmark/obli-results.jsonl")
ARMS = ("bm25", "semantic", "fusion")


def sample():
    questions = json.loads((ROOT/"ObliQA_test.json").read_bytes())
    if len({x["QuestionID"] for x in questions}) != 2786:
        raise ValueError("Unexpected split")
    return sorted(questions, key=lambda x: sha256(x["QuestionID"].encode()).digest())[:100]


def labels(rows, questions):
    def key(x):
        return str(x["DocumentID"]), x["PassageID"], " ".join(x["Passage"].split())
    ids = defaultdict(list)
    for r in rows:
        ids[key(r)].append(r["ID"])
    gold = {}
    for q in questions:
        refs = []
        for p in q["Passages"]:
            uid, = ids[key(p)]
            refs.append(uid)
        if not refs:
            raise ValueError("Empty reference")
        gold[q["QuestionID"]] = set(refs)
    return gold


def tokens(text):
    return re.findall(r"\w+", text.casefold())


def bm25(texts):
    counts = [Counter(tokens(t)) for t in texts]
    n = len(counts)
    avg = sum(map(lambda c: sum(c.values()), counts)) / n
    df = Counter(word for c in counts for word in c)
    postings = defaultdict(list)
    for i, c in enumerate(counts):
        norm = 1.2 * (.25 + .75 * sum(c.values()) / avg)
        for term, tf in c.items():
            weight = log((n+1)/(df[term]+.5))*tf*2.2/(tf+norm)
            postings[term].append((i, weight))
    index = {term: (np.array(a), np.array(b)) for term, entries in postings.items()
             for a, b in [zip(*entries)]}

    def search(question):
        scores = np.zeros(n)
        for word in dict.fromkeys(tokens(question)):
            if word in index:
                pos, value = index[word]
                scores[pos] += value
        return order(scores, positive=True)
    return search


def order(scores, positive=False):
    idx = np.argsort(-scores, kind="stable")
    return (idx[scores[idx] > 0] if positive else idx)[:100]


def fusion(n, *lists):
    scores = np.zeros(n)
    for rank in lists:
        scores[rank] += 1/(61+np.arange(len(rank)))
    return order(scores, positive=True)


def recall(gold, predictions, k):
    return len(gold.intersection(predictions[:k]))/len(gold)


async def run():
    rows = [r for r in corpus() if r["Passage"].strip()]
    texts = [r["Passage"] for r in rows]
    ids = [r["ID"] for r in rows]
    unique = dict.fromkeys(texts)
    key = sha256(json.dumps([MODEL, [s for t in unique for s in chunks(t)]]).encode()).hexdigest()
    cache = np.load(CACHE/"index.npz")
    client = LocalModels()
    if cache["key"].item() != key or await model_digest(client) != MODEL:
        raise ValueError("Index or model changed")
    offsets = {s: i for i, s in enumerate(unique)}
    vectors = cache["vectors"][[offsets[t] for t in texts]]
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
        raise ValueError("Invalid document vectors")
    search = bm25(texts)
    await client.embed(["search_query: warmup"])
    queries = []
    with OUT.open("x") as f:
        for q in sample():
            text = q["Question"]
            t = perf_counter()
            lexical = search(text)
            u = perf_counter()
            vec, = await client.embed(["search_query: "+text])
            semantic = order(vectors @ np.asarray(vec, dtype=np.float32))
            v = perf_counter()
            combined = fusion(len(ids), lexical, semantic)
            end = perf_counter()
            queries.append(vec)
            row = dict(id=q["QuestionID"])
            for arm, ranks, seconds in zip(ARMS, [lexical, semantic, combined], [u-t, v-u, end-t]):
                row[arm] = dict(top=[ids[i] for i in ranks[:5]], ms=round(seconds*1000, 4))
            print(json.dumps(row), file=f, flush=True)


    np.save(CACHE/"queries.npy", np.array(queries, dtype=np.float32))


def score():
    gold = labels(corpus(), sample())
    rows = [json.loads(line) for line in OUT.read_text().splitlines()]
    if len(rows) != 100 or [r["id"] for r in rows] != list(gold):
        raise ValueError("Missing or repeated question")
    for arm in ARMS:
        hits = np.array([[recall(gold[r["id"]], r[arm]["top"], k) for k in (1, 3, 5)] for r in rows])
        ms = [r[arm]["ms"] for r in rows]
        print(arm, hits.mean(axis=0), "full@5", sum(hits[:,2]==1),
              "any@5", sum(hits[:,2]>0), "p50/p95", np.percentile(ms, [50,95]))


if __name__ == "__main__":
    asyncio.run(run())
    score()
