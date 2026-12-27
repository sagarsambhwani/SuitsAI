from benchmark.obli import bm25
from benchmark.obli_context import contextual, neighbours, terms


def test_no_cross_document_leak_or_empty_query():
    rows = [dict(DocumentID=i, Passage=t) for i,t in
            [(1,"account closure"),(1,"within seven days"),(2,"other document")]]
    assert neighbours(rows) == [{1},{0},set()]
    rank = contextual(rows)
    assert list(rank("account")) == [0,1]
    assert list(rank("unrelated")) == []


def test_first_phrase_hit_is_preserved():
    rows = [dict(DocumentID=1, Passage=t) for t in
            ["loan","risk","loans","loan risk","risk risk","risk"]]
    first = bm25([terms(p["Passage"]) for p in rows])(terms("loan risk"))[0]
    assert first == contextual(rows)("loan risk")[0] == 3
