import asyncio
from dataclasses import replace
import json
import pytest

from services.review.preservation import (EvidencePage, pages, ranges, rankings,
                                         similarities, windows)
from benchmark.phase26g.audit import check
from benchmark.phase26g.run import HERE, read, references


def page(n, text, error=''):
    return EvidencePage(n, text, 'pypdf', 'a', {}, error)


@pytest.mark.parametrize('body', ['x'*1401, 'x'*960, 'z'*10000, 'one two. '*1024,
                                  'वर् ' * 1122, 'x'+' '*4000+'y', '𐐀\n'*2030])
def test_no_dropped_characters(body):
    spans = list(ranges(body))
    assert spans[0][0] == 0 and spans[-1][1] == len(body)
    assert all(0 < b-a <= 960 for a, b in spans)
    assert all(a < c <= b-320 for (a,b), (c,d) in zip(spans, spans[1:]))
    covered = set()
    for w in windows([page(1, body)]):
        w.verify(page(1, body))
        covered.update(range(w.start, w.end))
    assert all(i in covered for i,c in enumerate(body) if not c.isspace())


def test_links_and_reader_boundaries():
    first = page(1, 'term '*390)
    second = replace(page(2, 'condition'), reader='rapidocr')
    pool = windows([first, second, page(3, '', 'failed'), page(4, 'next')])
    for i, w in enumerate(pool[:-2]):
        assert w.following == i+1 and pool[i+1].previous == i
    assert pool[-2].following is None and pool[-1].previous is None
    with pytest.raises(ValueError):
        pool[-2].verify(replace(second, reader='pypdf'))
    with pytest.raises(ValueError):
        pool[0].verify(replace(first, text='drift'))
    with pytest.raises(ValueError):
        windows([first, replace(second, digest='other')])
    with pytest.raises(ValueError):
        windows([second])


def test_scanned_document_is_explicit_and_separate(monkeypatch):
    import pymupdf
    from services.extraction import models
    d = pymupdf.open()
    d.new_page()
    d.new_page().insert_text((60,60), 'digital')
    raw = d.tobytes()
    calls = []
    def fake(pdf, n):
        calls.append(n)
        return dict(text='recovered', spans=[], status='ok')
    monkeypatch.setattr(models, 'build', lambda name: (fake, {}))
    assert list(pages(raw))[0].error == 'blank' and not calls
    a, b = pages(raw, recognize=True)
    assert calls == [1] and a.reader == 'rapidocr' and a.text == 'recovered'
    assert b.reader == 'pypdf' and b.text.strip() == 'digital'
    monkeypatch.setattr(models, 'build', lambda name: (None, {}))
    bad, good = pages(raw, recognize=True)
    assert bad.error and not bad.text and good.text.strip() == 'digital'


def test_ranking_does_not_drop_tail_or_assign_empty_term_hits():
    texts = ['no'] * 32 + ['request']
    class Models:
        async def embed(self, items):
            return [[1 if 'request' in item else 0, 1] for item in items]
    values, = asyncio.run(similarities(Models(), ['request'], [page(1,s) for s in texts]))
    assert all(order[0] == 32 for order in rankings('request', texts, values).values())
    assert not rankings('unknown', texts, values)['lexical']
    with pytest.raises(ValueError):
        rankings('x', texts, values[:-1])


def test_previous_cases_and_fresh_ledger():
    hashes = {v['sha256'] for v in read('sources.json').values()}
    assert len(hashes) == 4
    for path in (HERE.parent/'exposure').glob('*.json'):
        values = set(json.loads(path.read_bytes())['sources'].values())
        if path.stem == 'phase26g':
            assert values == hashes
        elif path.stem in {'history', 'phase26b', 'phase26c', 'phase26d', 'phase26e', 'phase26f'}:
            assert hashes.isdisjoint(values)
    assert len(references()) == 18


def test_archive():
    rows = read('results.json')
    scores = read('scores.json')
    assert set(scores) == {r['key'] for r in rows}
    for row in rows:
        pool = row['methods']['dense']['count']
        assert all(len(s) == pool for s in scores[row['key']]['scores'])
        for name, result in row['methods'].items():
            if name != 'default':
                assert result['count'] == pool
                assert result['eligible'] == row['methods']['dense']['eligible']
            for hit in result['top']:
                assert hit['start'] >= 0 and 0 < hit['length'] <= (1400 if name == 'default' else 960)
                assert len(hit['hash']) == 64
                if hit['hit']:
                    assert hit['page'] == row['target']
    assert check(rows) == read('metrics.json')
    with pytest.raises(ValueError):
        check(rows[:-1])

def test_experimental_search_does_not_merge_neighbors():
    import pymupdf
    from services.review.experimental_search import search
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 60), 'first provision')
    doc.new_page().insert_text((60, 60), 'distinct target')
    doc.new_page()
    doc.new_page().insert_text((60, 60), 'last provision')
    raw = doc.tobytes()
    result = asyncio.run(search(raw, 'target', None, method='lexical'))
    assert result['unavailable'] == {3: 'blank'}
    hit, = result['suggestions']
    assert hit['passage']['page'] == 2 and hit['passage']['text'].strip() == 'distinct target'
    assert hit['previous']['page'] == 1 and hit['following'] is None
    assert not asyncio.run(search(raw, 'absent', None, method='lexical'))['suggestions']
