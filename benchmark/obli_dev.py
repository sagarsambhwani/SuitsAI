"""Diagnose misses using only the development split."""
from collections import Counter
from hashlib import sha256
import json
import re

from benchmark.obli import ROOT, bm25, corpus, labels


def questions():
    rows = json.loads((ROOT/"ObliQA_dev.json").read_bytes())
    return sorted(rows, key=lambda x: sha256(x["QuestionID"].encode()).digest())[:500]


def mentions(text, row):
    number = str(row["PassageID"]).strip(". ")
    return "." in number and bool(re.search(r"(?<![\w.])"+re.escape(number)+r"(?!\w|\.\d)", text, re.I))


def diagnose(rows, queries, rankings):
    lookup = {p["ID"]: i for i, p in enumerate(rows)}
    gold = labels(rows, queries)
    stats = Counter()
    for q, rank in zip(queries, rankings, strict=True):
        needed = {lookup[p] for p in gold[q["QuestionID"]]}
        hits = needed.intersection(rank[:5])
        missing = needed - hits
        stats["multi" if len(needed)>1 else "single"] += 1
        stats["partial" if hits and missing else "miss" if missing else "complete"] += 1
        for i in missing:
            stats["missing_refs"] += 1
            stats["in_6_100"] += int(i in rank[5:])
            stats["query_mentions_id"] += int(mentions(q["Question"], rows[i]))
            related = [j for j in hits if rows[i]["DocumentID"] == rows[j]["DocumentID"]]
            if related:
                stats["same_doc_hit"] += 1
                stats["within_3"] += int(any(abs(i-j)<=3 for j in related))
                stats["linked"] += int(any(mentions(rows[j]["Passage"], rows[i]) or
                                            mentions(rows[i]["Passage"], rows[j]) for j in related))
    return dict(stats)


if __name__ == "__main__":
    rows = [p for p in corpus() if p["Passage"].strip()]
    qs = questions()
    search = bm25([r["Passage"] for r in rows])
    ranks = [list(search(q["Question"])) for q in qs]
    print(diagnose(rows, qs, ranks))

