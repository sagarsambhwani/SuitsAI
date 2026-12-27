from benchmark.phase22 import decompose, merge


def test_split_and_short_lists():
    assert decompose("Which banks and insurers qualify?") == []
    a = "When must firms retain records"
    b = "who may inspect the archive?"
    assert decompose(a + ", and " + b) == [a, b]
    assert len(decompose("; ".join([a]*5))) == 3


def test_merge_keeps_budget_and_deduplicates():
    base = list(range(100))
    assert merge(base, []) == base[:5]
    result = merge(base, [[9, 40], [9, 80]])
    assert result == merge(base, [[9, 40]])
    assert result[:2] == [0, 1] and 9 in result
    assert len(set(result)) == len(result) == 5
    assert merge([], [[], []]) == []
