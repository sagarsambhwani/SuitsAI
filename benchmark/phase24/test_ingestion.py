import pytest

from benchmark.phase24.coverage import Page, boundary, index, measure, contains, manifest
from benchmark.phase24.structure import matched_row, edge, note_present


@pytest.mark.parametrize("length", [1, 1399, 1400, 1401, 2801, 7000])
def test_gap_index_is_lossless_and_bounded(length):
    text = "  " + "a" * length + "  "
    page = Page(8, text)
    spans, missing, extras = index(page)
    covered = set()
    for span in spans:
        assert span.text == text[span.start:span.end]
        covered.update(range(span.start, span.end))
    assert set(missing) == set(range(2, length + 2)) - covered
    for a, b in extras:
        assert 0 <= a < b <= len(text) and b - a <= 1400
        covered.update(range(a, b))
    assert set(range(2, length + 2)) <= covered


def test_window_cannot_be_reported_as_a_clause():
    page = Page(1, "x" * 1500 + "marker")
    assert measure(page, [("probe", ["marker"])])["anchors"]["probe"] == [True, False, True]


def test_never_splice_cells_across_rows_or_swap_columns():
    table = [[["Transfer", "12", "44"], ["Cash", "18", "64"]]]
    assert matched_row(table, ["cash", "18", "64"])
    assert not matched_row(table, ["transfer", "18", "64"])
    assert not matched_row(table, ["cash", "64", "18"])


def test_preserve_markers_and_currency():
    assert note_present("Limits*\n* Excludes fees", ["limits", "*", "Excludes fees"])
    assert not note_present("Limits\n* Excludes fees", ["limits", "*", "Excludes fees"])
    assert not contains("Pay 100", ["₹100"])


def test_distinct_page_citations_and_contamination():
    left, right = Page(4, "x" * 900 + "Applies"), Page(5, "today. Unrelated heading")
    assert boundary(left, right) == [(4, 207, 907), (5, 0, 24)]
    assert edge(left, right, ["applies", "today"])
    assert edge(left, right, ["applies", "unrelated heading"])
    with pytest.raises(ValueError):
        boundary(left, Page(6, "today"))


def test_frozen_sets():
    rows = manifest("sources") + manifest("fresh")
    assert len(set(x["sha256"] for x in rows)) == len(rows) == 68
    assert len(manifest("anchors")) == 17
    assert len(manifest("labels")["fresh"]) == 16

def test_footnote_link_must_be_unique_and_in_order():
    from benchmark.phase24.footnotes import links
    body = [("Label", False), ("1", True)]
    note = [("1 Explanation", False)]
    assert len(list(links([body, note]))) == 1
    for sequence in ([note, body], [body, body, note], [body, note, note], [body]):
        assert list(links(sequence)) == []


def test_substitution_fails_source_check(tmp_path, monkeypatch):
    from benchmark.phase24 import coverage
    monkeypatch.setattr(coverage, "DATA", tmp_path)
    (tmp_path / "example.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        coverage.source({"id": "example", "sha256": "bad"})
