"""Read-only alternate scoring and top-five reconstruction for Phase 21."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

from benchmark.obli import corpus, labels, sample, tokens
from benchmark.obli_context import terms
from benchmark.obli_dev import questions
from benchmark.phase21 import fresh


def rebuild(rows, candidate):
    transform = terms if candidate else str
    counts = [Counter(tokens(transform(p["Passage"]))) for p in rows]
    lengths = [sum(c.values()) for c in counts]
    avg = sum(lengths)/len(lengths)
    postings = defaultdict(list)
    for i, counts_i in enumerate(counts):
        for word, tf in counts_i.items():
            postings[word].append((i, tf))

    def rank(text):
        scores = defaultdict(float)
        for word in dict.fromkeys(tokens(transform(text))):
            hits = postings.get(word, [])
            idf = math.log((len(rows)+1)/(len(hits)+.5))
            for i, tf in hits:
                scores[i] += idf*tf*2.2/(tf+1.2*(.25+.75*lengths[i]/avg))
        ordered = sorted(scores, key=lambda i:(-scores[i], i))[:100]
        if candidate and ordered:
            adjusted = Counter()
            for k,i in enumerate(ordered):
                adjusted[i] += 1/(10+k)
                if k < 10:
                    for dist in range(1,4):
                        for j in [i-dist,i+dist]:
                            if 0 <= j < len(rows) and rows[i]["DocumentID"] == rows[j]["DocumentID"]:
                                adjusted[j] += .26/((10+k)*dist)
            adjusted[ordered[0]] = 1
            ordered = sorted(adjusted, key=lambda j:(-adjusted[j],j))
        return [rows[i]["ID"] for i in ordered[:5]]
    return rank


def audit():
    docs = corpus()
    rows = [p for p in docs if p["Passage"].strip()]
    dev, test = questions(), fresh()
    seen = sample()+dev
    if {q["QuestionID"] for q in test} & {q["QuestionID"] for q in seen}:
        raise ValueError("Prior question reused")
    previous = set().union(*labels(docs,seen).values())
    gold = labels(docs,test)
    print("fresh questions sharing any earlier reference",sum(bool(previous & g) for g in gold.values()))
    for arm in ["base","candidate"]:
        rank = rebuild(rows, arm == "candidate")
        for split,qs in [("dev",dev),("fresh",test)]:
            gold = labels(docs,qs)
            records = list(map(json.loads,Path(f"benchmark/phase21-{split}.jsonl").read_text().splitlines()))
            if len(gold)!=500 or list(gold)!=[r["id"] for r in records]:
                raise ValueError("Sample mismatch")
            scores = []
            for q,r in zip(qs, records, strict=True):
                top = rank(q["Question"])
                expected = gold[r["id"]]
                if top != r[arm]["top"] or sorted(expected-set(top)) != r[arm]["missing"]:
                    raise ValueError((arm,split,r["id"]))
                scores.append([sum(uid in top[:k] for uid in expected)/len(expected) for k in (1,3,5)])
            print(arm,split,[sum(v)/500 for v in zip(*scores)])


if __name__ == "__main__":
    audit()
