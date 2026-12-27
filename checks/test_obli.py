import numpy as np
import pytest

from benchmark.obli import bm25, chunks, fusion, labels, order, recall


def test_partial_credit():
    assert recall({"a", "b"}, ["a", "a", "x"], 3) == .5
    assert recall({"a", "b"}, ["x", "a", "b"], 1) == 0


def test_ranking():
    assert bm25(["Fee fee", "fee loan", "loan"])("FEE").tolist() == [0, 1]
    assert bm25(["fee", "loan"])("other").size == 0
    assert order(np.array([.2, -.3, .2])).tolist() == [0, 2, 1]
    assert fusion(4, np.array([0, 1]), np.array([2, 1])).tolist() == [1, 0, 2]


def test_mapping():
    passage = dict(DocumentID=1, PassageID="1", Passage="loan fee")
    q = dict(QuestionID="A", Passages=[passage])
    rows = [dict(passage, ID="a"), dict(passage, ID="b", Passage="other")]
    assert labels(rows, [q]) == {"A": {"a"}}
    with pytest.raises(ValueError):
        labels(rows + rows, [q])
    assert "".join(chunks("hello" * 1000)) == "hello" * 1000
