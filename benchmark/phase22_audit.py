"""Audit selection, ranking merge and missed opportunities using the same lexical index."""
from collections import Counter
import json
from pathlib import Path

from benchmark.phase22 import contextual, corpus, decompose, fresh, labels, previous, questions, sample


def alternate(base, subqueries):
    scores = {i:1/(6+k) for k,i in enumerate(base)}
    for i in set().union(*(set(q[:10]) for q in subqueries)):
        best = min(q.index(i) for q in subqueries if i in q[:10])
        scores[i] = scores.get(i,0)+.075/(best+1)
    candidates = sorted(scores,key=lambda i:(-scores[i],i))
    return (base[:2]+[i for i in candidates if i not in base[:2]])[:5]


def audit():
    docs = corpus()
    rows = [p for p in docs if p["Passage"].strip()]
    rank = contextual(rows)
    seen = questions()+previous()+sample()
    old = set().union(*labels(docs,seen).values())
    test = fresh()
    if {x["QuestionID"] for x in test} & {x["QuestionID"] for x in seen}:
        raise ValueError("Question reused")
    for split,qs in [("dev",questions()),("fresh",test)]:
        records = list(map(json.loads,Path(f"benchmark/phase22-{split}.jsonl").read_text().splitlines()))
        gold = labels(docs,qs)
        if len(gold)!=500 or list(gold)!=[r["id"] for r in records]:
            raise ValueError("Wrong sample")
        counts = Counter()
        for q,r in zip(qs,records,strict=True):
            required = gold[r["id"]]
            multi = len(required)>1
            counts["prior_overlap"] += bool(old & required)
            base = rank(q["Question"]).tolist()
            parts = decompose(q["Question"])
            if len(parts)!=r["parts"]:
                raise ValueError("Split mismatch")
            sub = [rank(p).tolist() for p in parts]
            merged = alternate(base,sub)
            ids = lambda seq: [rows[i]["ID"] for i in seq]
            extra = required.intersection(ids(i for s in sub for i in s[:10]))-set(ids(base[:5]))
            counts["changed_set"] += set(base[:5])!=set(merged)
            if multi:
                counts["multi_split"] += bool(parts)
                counts["multi_extra_available"] += bool(extra)
                counts["multi_extra_recovered"] += bool(extra.intersection(ids(merged)))
            for arm,ranking in [("base",base[:5]),("candidate",merged)]:
                top = ids(ranking)
                if top!=r[arm]["top"] or sorted(required-set(top))!=r[arm]["missing"]:
                    raise ValueError((split,arm,r["id"]))
                counts[arm+"_full"] += required.issubset(top)
                counts[arm+"_recall"] += len(required.intersection(top))/len(required)/500
        print(split,counts,flush=True)


if __name__=="__main__":
    audit()
