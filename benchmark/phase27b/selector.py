"""Generate traceable context for offline evaluation only."""
from dataclasses import dataclass
from itertools import pairwise

from services.review.documents import obligations, passages


@dataclass(frozen=True)
class Span:
    page: int
    start: int
    end: int


def arms(doc):
    def single(p):
        return (Span(p.page,p.start,p.end),)

    filtered = [single(p) for p,_,_ in obligations(doc)]
    windows = [single(p) for p in passages(doc)]
    edges = [(Span(a.number,max(0,len(a.text)-480),len(a.text)),
              Span(b.number,0,min(480,len(b.text))))
             for a,b in pairwise(doc.read())]
    return dict(filtered=filtered, all_windows=windows, adjacent=windows+edges)

