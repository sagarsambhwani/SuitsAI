"""Focused unit tests for Phase 31B deterministic reconstruction fixes."""
from benchmark.phase31b.reconstruct import (
    deduplicate_metadata_tables,
    is_standalone_table_caption,
    resolve_references,
)


def test_exact_annex_reference_no_substring_fanout():
    nodes = [
        {'id': 'D:N1', 'kind': 'heading', 'label': 'Annex I', 'title': 'Annex I – Summary', 'pages': [1], 'text': 'Annex I – Summary'},
        {'id': 'D:N2', 'kind': 'heading', 'label': 'Annex II', 'title': 'Annex II – Form', 'pages': [2], 'text': 'Annex II – Form'},
        {'id': 'D:N3', 'kind': 'heading', 'label': 'Annexes', 'title': 'List of Annexes', 'pages': [3], 'text': 'List of Annexes'},
        {'id': 'D:N4', 'kind': 'clause', 'label': '5', 'title': '5: Refer Annex I and Annexes', 'pages': [4], 'text': 'Refer Annex I and Annexes for details.'},
    ]
    edges, unresolved = resolve_references(nodes)
    assert len(edges) == 1, edges
    assert edges[0]['from'] == 'D:N4' and edges[0]['to'] == 'D:N1'
    assert not any(e['to'] in ('D:N2', 'D:N3') for e in edges)
    assert len(unresolved) == 0


def test_ambiguous_reference_stays_unresolved():
    nodes = [
        {'id': 'D:N1', 'kind': 'clause', 'label': '1', 'title': '1: First', 'pages': [1], 'text': 'First clause.'},
        {'id': 'D:N2', 'kind': 'clause', 'label': '1', 'title': '1: Duplicate', 'pages': [2], 'text': 'Second clause numbered 1.'},
        {'id': 'D:N3', 'kind': 'clause', 'label': '2', 'title': '2: Ref', 'pages': [3], 'text': 'See paragraph 1 for scope.'},
    ]
    edges, unresolved = resolve_references(nodes)
    assert edges == []
    assert len(unresolved) == 1 and unresolved[0]['reason'] == 'ambiguous'
    assert unresolved[0]['candidates'] == ['D:N1', 'D:N2']


def test_standalone_table_caption_rejects_prose():
    assert is_standalone_table_caption('Table - 1')
    assert is_standalone_table_caption('Table 2: Maximum Liability')
    assert not is_standalone_table_caption('Table 3 of Annexure 1 and mandatorily register the complaint.')
    assert not is_standalone_table_caption('Table 1 shall apply to all accounts.')


def test_metadata_table_dedup_preserves_body_tables():
    hdr_rows = [['Doc', 'Policy v1'], ['Status', 'Approved']]
    body_rows = [['Account', 'Limit'], ['SB', '10000']]
    stream = [
        {'kind': 'table', 'page': 1, 'bbox': [10, 10, 500, 80], 'rows': hdr_rows, 'text': 'hdr'},
        {'kind': 'table', 'page': 2, 'bbox': [10, 10, 500, 80], 'rows': hdr_rows, 'text': 'hdr'},
        {'kind': 'table', 'page': 3, 'bbox': [10, 10, 500, 80], 'rows': hdr_rows, 'text': 'hdr'},
        # Substantive body table repeated in middle of pages 2 & 3 must stay!
        {'kind': 'table', 'page': 2, 'bbox': [10, 300, 500, 420], 'rows': body_rows, 'text': 'body'},
        {'kind': 'table', 'page': 3, 'bbox': [10, 300, 500, 420], 'rows': body_rows, 'text': 'body'},
    ]
    kept, suppressed = deduplicate_metadata_tables(stream, {1: 800, 2: 800, 3: 800})
    assert len(suppressed) == 2  # pages 2 & 3 header tables only
    assert sum(1 for x in kept if x['text'] == 'hdr') == 1
    assert sum(1 for x in kept if x['text'] == 'body') == 2
