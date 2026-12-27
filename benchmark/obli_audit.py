"""Offline replay with alternate lexical, rank fusion and scoring implementations."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
import sys
import re

import numpy as np

from benchmark.obli_index import CACHE, ROOT, corpus
from benchmark.obli import MODEL, OUT


def audit():
    docs = corpus()
    rows = [p for p in docs if p["Passage"].strip()]
    test = json.loads((ROOT/"ObliQA_test.json").read_bytes())
    test.sort(key=lambda q: sha256(q["QuestionID"].encode()).hexdigest())
    results = list(map(json.loads, OUT.read_text().splitlines()))
    if len(results) != 100:
        raise ValueError("Unexpected run size")
    words = [Counter(re.findall(r"\w+", d["Passage"].casefold())) for d in rows]
    n = len(words)
    sizes = np.array([sum(c.values()) for c in words])
    index = np.load(CACHE/"index.npz")
    if index["model"].item() != MODEL:
        raise ValueError("Wrong model")
    parts = np.vstack([np.load(CACHE/f"{index['key'].item()}-{i}.npy") for i in range(0, 13592, 256)])
    if not np.allclose(np.linalg.norm(parts, axis=1), 1, atol=1e-5):
        raise ValueError("Invalid cached chunk norm")
    lookup = {}
    pos = 0
    for d in rows:
        text = d["Passage"]
        if text in lookup:
            continue
        end = pos+math.ceil(len(text)/1200)
        vec = parts[pos:end].mean(axis=0)
        lookup[text] = vec/np.linalg.norm(vec)
        pos = end
    if pos != len(parts) or not np.allclose(list(lookup.values()), index["vectors"], atol=1e-6):
        raise ValueError("Pooling mismatch")
    vectors = np.vstack([lookup[d["Passage"]] for d in rows])
    queries = np.load(CACHE/"queries.npy")
    if queries.shape != (100,vectors.shape[1]) or not np.allclose(np.linalg.norm(queries,axis=1),1):
        raise ValueError("Invalid query cache")
    hits = defaultdict(list)
    failures = []
    for q, result, vec in zip(test[:100], results, queries, strict=True):
        if result["id"] != q["QuestionID"]:
            raise ValueError("Sample mismatch")
        gold = set()
        for p in q["Passages"]:
            uid, = [d["ID"] for d in rows if str(d["DocumentID"]) == str(p["DocumentID"])
                    and d["PassageID"] == p["PassageID"] and d["Passage"].split() == p["Passage"].split()]
            gold.add(uid)
        lexical = np.zeros(n)
        for term in dict.fromkeys(re.findall(r"\w+", q["Question"].casefold())):
            freq = np.fromiter((w.get(term, 0) for w in words), float)
            df = np.count_nonzero(freq)
            lexical += np.log1p((n-df+.5)/(df+.5))*freq*2.2/(freq+.3+.9*sizes/sizes.mean())
        ranks = {
            "bm25": [i for i in sorted(range(n), key=lambda i:-lexical[i])[:100] if lexical[i]>0],
            "semantic": list(np.argsort(-(vectors @ vec), kind="stable")[:100])
        }
        fused = Counter()
        for ranking in ranks.values():
            for rank, i in enumerate(ranking,1):
                fused[i] += 1/(60+rank)
        ranks["fusion"] = sorted(fused, key=lambda i:(-fused[i],i))
        for arm, ranked in ranks.items():
            top = [rows[i]["ID"] for i in ranked[:5]]
            if top != result[arm]["top"] or not 0 < result[arm]["ms"] < math.inf:
                raise ValueError((result["id"],arm,"ranking or latency"))
            counts = [sum(uid in top[:k] for uid in gold) for k in (1,3,5)]
            hits[arm].append([x/len(gold) for x in counts])
            if counts[-1] < len(gold):
                failures.append(dict(id=result["id"],arm=arm,missing=sorted(gold-set(top))))
    for arm, values in hits.items():
        print(arm, np.mean(values,axis=0), "multi",np.mean([v[-1] for v,q in zip(values,test)
              if len(q["Passages"])>1]),"complete",sum(v[-1]==1 for v in values))
    print("partial or missed",len(failures))
    return failures


if __name__ == "__main__":
    failures = audit()
    path = OUT.with_name("obli-misses.jsonl")
    if "--write" in sys.argv:
        with path.open("x") as f:
            for row in failures:
                print(json.dumps(row), file=f)
    elif list(map(json.loads, path.read_text().splitlines())) != failures:
        raise ValueError("Archived misses differ")
