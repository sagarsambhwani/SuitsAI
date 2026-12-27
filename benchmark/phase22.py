"""Evaluate clause decomposition against frozen Phase 21 retrieval."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter

from benchmark.obli import ROOT, corpus, labels, sample, tokens
from benchmark.obli_context import contextual
from benchmark.obli_dev import questions
from benchmark.phase21 import fresh as previous, report


BOUNDARY = re.compile(r"\s*(?:[;?]|,?\s+\b(?:and|or|as well as)\b)\s+", re.I)


def decompose(text):
    parts = BOUNDARY.split(text)
    # Avoid turning short coordinated nouns into standalone queries.
    groups = []
    pending = ""
    for piece in parts:
        pending = (pending+" "+piece).strip()
        if len(tokens(pending)) >= 5:
            groups.append(pending)
            pending = ""
    if pending and groups:
        groups[-1] += " "+pending
    if len(groups) < 2:
        return []
    return groups[:2]+[" ".join(groups[2:])] if len(groups)>3 else groups


def merge(base, subs):
    if not subs:
        return list(base[:5])
    scores = Counter({int(i): 1/(6+k) for k,i in enumerate(base)})
    bonus = {}
    for ranking in subs:
        for k,i in enumerate(ranking[:10]):
            bonus[int(i)] = max(bonus.get(int(i),0), .075/(1+k))
    scores.update(bonus)
    kept = list(map(int,base[:2]))
    rest = sorted(set(scores)-set(kept),key=lambda i:(-scores[i],i))
    return (kept+rest)[:5]


def fresh():
    def norm(q):
        return " ".join(q["Question"].casefold().split())
    used = {norm(q) for split in ["train","dev"] for q in
            json.loads((ROOT/f"ObliQA_{split}.json").read_bytes())}
    used.update(map(norm,sample()+previous()))
    pool = json.loads((ROOT/"ObliQA_test.json").read_bytes())
    selected = []
    for q in sorted(pool,key=lambda q:sha256(q["QuestionID"].encode()).digest()):
        if norm(q) in used:
            continue
        selected.append(q)
        used.add(norm(q))
        if len(selected)==500:
            return selected
    raise ValueError("Too few questions")


def run(split):
    docs = corpus()
    rows = [p for p in docs if p["Passage"].strip()]
    search = contextual(rows)
    qs = questions() if split=="dev" else fresh()
    records = []
    for n,q in enumerate(qs):
        text = q["Question"]
        row = dict(id=q["QuestionID"])
        for arm in (["base","candidate"] if n%2==0 else ["candidate","base"]):
            start = perf_counter()
            ranking = search(text)
            if arm=="candidate":
                parts = decompose(text)
                row["parts"] = len(parts)
                ranking = merge(ranking,[search(p) for p in parts])
            elapsed = perf_counter()-start
            row[arm] = dict(top=[rows[i]["ID"] for i in ranking[:5]],ms=round(1000*elapsed,4))
        records.append(row)
    gold = labels(docs,qs)
    with Path("benchmark",f"phase22-{split}.jsonl").open("x") as out:
        for row in records:
            for arm in ["base","candidate"]:
                row[arm]["missing"] = sorted(gold[row["id"]]-set(row[arm]["top"]))
            print(json.dumps(row),file=out)
    print(Counter(r["parts"] for r in records))
    report(records,gold)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split",choices=["dev","fresh"])
    run(parser.parse_args().split)
