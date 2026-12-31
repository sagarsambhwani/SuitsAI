"""Opt-in, read-only evidence index. OCR offsets never enter native review citations."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re

from pypdf import PdfReader

from .documents import MAX_BYTES


@dataclass(frozen=True)
class EvidencePage:
    number: int
    text: str
    reader: str
    digest: str
    provenance: dict
    error: str = ''


def pages(raw, *, recognize=False):
    if not 0 < len(raw) <= MAX_BYTES or not raw.startswith(b'%PDF-'):
        raise ValueError('Invalid PDF input')
    pdf = PdfReader(BytesIO(raw))
    if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 200:
        raise ValueError('Unsupported PDF')
    identity = sha256(raw).hexdigest()
    remaining = 500_000
    scan = None
    try:
        for number, page in enumerate(pdf.pages, 1):
            reader, meta, text, error = 'pypdf', {}, '', ''
            try:
                text = page.extract_text() or ''
                if recognize and not text.strip():
                    import pymupdf
                    from services.extraction.models import build
                    reader = 'rapidocr'
                    if scan is None:
                        scan = pymupdf.open(stream=raw, filetype='pdf')
                    if len(scan) != len(pdf.pages):
                        raise ValueError('Reader page count disagreement')
                    engine, version = build(reader)
                    result = engine(scan, number)
                    text = result.pop('text')
                    meta = dict(result, version=version)
                if not text.strip():
                    error = 'blank'
            except Exception as exc:
                text, error = '', type(exc).__name__
            remaining -= len(text)
            if remaining < 0:
                raise ValueError('Document too large')
            yield EvidencePage(number, text, reader, identity, meta, error)
    finally:
        if scan is not None:
            scan.close()


@dataclass(frozen=True)
class Window:
    page: int
    start: int
    end: int
    text: str
    reader: str
    digest: str
    previous: int | None
    following: int | None

    def verify(self, page):
        if (page.error or (self.digest, self.reader, self.page) !=
                (page.digest, page.reader, page.number) or
                not 0 <= self.start < self.end <= len(page.text) or
                self.text != page.text[self.start:self.end]):
            raise ValueError('Evidence location changed')


def ranges(text, size=960, overlap=320):
    """Keep exact characters, including whitespace. Never drop an oversized token."""
    if not 0 < overlap <= size // 2:
        raise ValueError('Invalid window overlap')
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            floor = end - size // 6
            end = next((j for j in range(end, floor, -1) if text[j-1].isspace()), end)
        yield start, end
        if end == len(text):
            break
        step = end - overlap
        start = next((j for j in range(step, max(start, step - size // 6), -1)
                      if text[j-1].isspace()), step)


def windows(pages):
    """Links are indexes into this exact list. Never bridge an unreadable page."""
    from dataclasses import replace

    out = []
    previous = None
    identity = None
    for n, page in enumerate(pages, 1):
        if n != page.number or (identity is not None and page.digest != identity):
            raise ValueError('Mixed documents or missing page')
        identity = page.digest
        if page.error or not page.text.strip():
            previous = None
            continue
        for a, b in ranges(page.text):
            body = page.text[a:b]
            if not body.strip():
                continue
            if previous is not None:
                out[previous] = replace(out[previous], following=len(out))
            out.append(Window(n, a, b, body, page.reader, identity, previous, None))
            previous = len(out) - 1
    return out


def lexical(query, texts):
    from collections import Counter
    from math import log

    def tokens(s):
        return Counter(re.findall(r'\w+', s.casefold()))

    rows = [tokens(t) for t in texts]
    terms = tokens(query)
    df = Counter(k for r in rows for k in r if k in terms)
    n = len(rows)
    average = sum(r.total() for r in rows) / max(1, n) or 1
    for row in rows:
        weight = 1.2 * (0.25 + 0.75 * row.total() / average)
        yield sum(log(1 + (n - df[w] + .5) / (df[w] + .5)) *
                  row[w] * 2.2 / (row[w] + weight) for w in terms if row[w])


def rankings(query, texts, similarities):
    if len(texts) != len(similarities):
        raise ValueError('Missing embeddings')
    def order(scores):
        return sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
    dense = order(similarities)
    bm25 = list(lexical(query, texts))
    words = [i for i in order(bm25) if bm25[i] > 0]
    combined = [0.] * len(texts)
    for indexes in (dense, words):
        for position, index in enumerate(indexes, 1):
            combined[index] += 1 / (60 + position)
    return dict(dense=dense, lexical=words, combined=order(combined))


async def similarities(models, queries, pool):
    """Batch the whole pool without dropping trailing sections or changing model inputs."""
    if not queries or not all(q.strip() for q in queries):
        raise ValueError('Empty query')
    vectors = await models.embed(['search_query: ' + q for q in queries])
    if len(vectors) != len(queries):
        raise ValueError('Missing queries')
    scores = [[] for _ in queries]
    for start in range(0, len(pool), 16):
        batch = pool[start:start+16]
        docs = await models.embed(['search_document: ' + span.text for span in batch])
        if len(docs) != len(batch):
            raise ValueError('Missing passage')
        for row, query in zip(scores, vectors, strict=True):
            row.extend(sum(x*y for x, y in zip(query, v, strict=True)) for v in docs)
    return scores
