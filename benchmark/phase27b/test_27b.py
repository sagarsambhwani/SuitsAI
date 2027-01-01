import json
from pathlib import Path
import random

import pytest

from benchmark.phase27b.audit import HERE, audit, controls, covers, locate, norm, summarize
from benchmark.phase27b.selector import arms, Span
from services.review.core import Document, Page


def test_normalized_positions():
    raw = '\t  alpha \r\n beta\u00a0gamma  '
    span = locate(raw,'beta gamma',4)
    assert span.page==4 and raw[span.start:span.end]=='beta\u00a0gamma'
    assert locate('abc abc','abc',1)=='duplicate'
    assert locate('abc abc','abc',1,'tail')==Span(1,4,7)
    assert locate('abc abc','abc',1,'head')==Span(1,0,3)
    assert locate('abc','b',1,'head')=='mismatch'
    assert locate('abc','',1)=='empty'
    assert norm(raw)=='alpha beta gamma'


def test_same_window_and_exact_page_required():
    a,b = Span(1,0,8), Span(2,0,8)
    assert not covers((a,), (a,b))
    assert not covers((b,), (a,))
    assert not covers((a,b), (Span(1,0,9),))
    assert covers((a,b), (Span(1,2,8),Span(2,1,6)))


def test_coverage_on_random_text_and_lengths():
    rng = random.Random(27)
    pages = [Page(i,''.join(rng.choices('ab1.\n\t ?',k=n))+'!')
             for i,n in enumerate([1,479,480,481,600,961,2048,5200],1)]
    doc = Document.create('control',b'x',pages)
    groups = arms(doc)
    assert set(groups['filtered'])<=set(groups['all_windows'])<=set(groups['adjacent'])
    edges = [w for w in groups['adjacent'] if len(w)==2]
    assert len(edges)==len(pages)-1
    for i,(a,b) in enumerate(edges,1):
        assert a.page==i and b.page==i+1
        assert a.end==len(pages[i-1].text) and b.start==0
        assert a.end-a.start<=480 and b.end<=480
    for p in pages:
        mask = set()
        for window in groups['all_windows']:
            s, = window
            if s.page==p.number:
                assert 0<=s.start<s.end<=len(p.text)
                mask.update(range(s.start,s.end))
        assert all(i in mask for i,c in enumerate(p.text) if not c.isspace())


def test_archived_counts():
    data = json.loads((HERE/'results.json').read_bytes())
    manifest = json.loads((HERE/'manifest.json').read_bytes())
    assert set(data['files'])=={k for k,v in manifest['files'].items() if not v['excluded']}
    assert data['controls']==summarize(controls())
    assert data['readable']==summarize(data['files'].values())
    for row in data['files'].values():
        if 'error' in row:
            assert row['pages']==row['edges']+1
            continue
        for counts in row['probes'].values():
            assert counts['total']==sum(counts.get(k,0) for k in ('matched','mismatch','duplicate','empty'))
            assert counts['filtered']<=counts['all_windows']<=counts['adjacent']<=counts['matched']


def test_pinned_public_replay():
    files = json.loads((HERE/'manifest.json').read_bytes())['files']
    if any(not Path(f'downloads/{k}.pdf').exists() for k,v in files.items() if not v['excluded']):
        pytest.skip('Public PDF archive unavailable')
    assert audit(Path('downloads'))==json.loads((HERE/'results.json').read_bytes())
