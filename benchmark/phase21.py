"""Frozen paired retrieval experiment. Only questions enter the ranking functions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from benchmark.obli import ROOT, bm25, corpus, labels, recall, sample
from benchmark.obli_context import contextual
from benchmark.obli_dev import questions, diagnose


def fresh():
    def norm(q):
        return " ".join(q["Question"].casefold().split())
    used = {norm(q) for split in ["train", "dev"] for q in
            json.loads((ROOT/f"ObliQA_{split}.json").read_bytes())}
    used.update(map(norm, sample()))
    pool = json.loads((ROOT/"ObliQA_test.json").read_bytes())
    selected = []
    for q in sorted(pool,key=lambda q: sha256(q["QuestionID"].encode()).digest()):
        if norm(q) not in used:
            selected.append(q)
            used.add(norm(q))
        if len(selected) == 500:
            return selected
    raise ValueError("Insufficient fresh questions")


def run(split):
    docs = corpus()
    rows = [p for p in docs if p["Passage"].strip()]
    qs = questions() if split == "dev" else fresh()
    searches = [("base",bm25([p["Passage"] for p in rows])), ("candidate",contextual(rows))]
    ids = [p["ID"] for p in rows]
    ranks = {name: [] for name,_ in searches}
    out = Path("benchmark",f"phase21-{split}.jsonl")
    records = []
    for i,q in enumerate(qs):
        record = {"id":q["QuestionID"]}
        for name,search in (searches if i%2==0 else searches[::-1]):
            start = perf_counter()
            ranked = search(q["Question"])
            elapsed = perf_counter()-start
            ranks[name].append(list(map(int, ranked)))
            record[name] = dict(top=[ids[j] for j in ranked[:5]], ms=round(elapsed*1000,4))
        records.append(record)
    gold = labels(docs, qs)
    with out.open("x") as f:
        for record in records:
            for arm in ranks:
                entry = record[arm]
                entry["missing"] = sorted(gold[record["id"]]-set(entry["top"]))
            print(json.dumps(record), file=f)
    for arm in ranks:
        print(arm, diagnose(rows, qs, ranks[arm]))
    report(records,gold)


def report(records, gold):
    for multi in [False, True]:
        group = [r for r in records if not multi or len(gold[r["id"]])>1]
        scores = []
        for arm in ("base","candidate"):
            hits = np.array([[recall(gold[r["id"]],r[arm]["top"],k) for k in (1,3,5)] for r in group])
            scores.append(hits)
            print(len(group),arm,hits.mean(axis=0),"full",sum(hits[:,2]==1),
                  "ms",np.percentile([r[arm]["ms"] for r in group],[50,95]))
        delta = scores[1]-scores[0]
        rng = np.random.default_rng(21)
        boot = rng.integers(0,len(group),size=(10000,len(group)))
        for k,d in zip([1,3,5],delta.T):
            print(k,"wins losses",sum(d>0),sum(d<0),np.percentile(d[boot].mean(axis=1),[2.5,97.5]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev","fresh"])
    run(parser.parse_args().split)
