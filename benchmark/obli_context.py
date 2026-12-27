"""Lexical retrieval with phrase features and bounded local evidence."""
from functools import lru_cache

import numpy as np
from nltk.stem.snowball import EnglishStemmer

from benchmark.obli import bm25, order, tokens

stem = lru_cache(maxsize=100000)(EnglishStemmer().stem)


def terms(text):
    words = [stem(w) for w in tokens(text)]
    return " ".join(words + [a+"__"+b for a,b in zip(words,words[1:])])


def neighbours(rows):
    links = [set() for _ in rows]
    for i, p in enumerate(rows):
        for j in range(max(0,i-3),i):
            if p["DocumentID"] == rows[j]["DocumentID"]:
                links[i].add(j)
                links[j].add(i)
    return links


def contextual(rows):
    search = bm25([terms(p["Passage"]) for p in rows])
    links = neighbours(rows)

    def rank(text):
        ranked = search(terms(text))
        scores = np.zeros(len(rows))
        for k, i in enumerate(ranked):
            scores[i] += 1/(10+k)
            if k < 10:
                for j in links[i]:
                    scores[j] += .26/((10+k)*abs(i-j))
        if len(ranked):
            scores[ranked[0]] = 1.0
        return order(scores, positive=True)
    return rank
