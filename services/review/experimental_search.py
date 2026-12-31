"""Explicit experimental search over one PDF. No finding or review event is created."""
import argparse
import asyncio
from dataclasses import asdict
import json
from pathlib import Path

from .models import LocalModels
from .preservation import pages, rankings, similarities, windows


async def search(raw, query, models, *, recognize=False, method='combined', limit=3):
    if method not in ('dense', 'lexical', 'combined') or not query.strip() or limit < 1:
        raise ValueError('Invalid search settings')
    extracted = list(pages(raw, recognize=recognize))
    pool = windows(extracted)
    missing = {p.number: p.error for p in extracted if p.error}
    result = dict(document=extracted[0].digest, method=method, candidate_count=len(pool),
                  page_count=len(extracted), unavailable=missing, suggestions=[])
    if not pool:
        return result
    scores = [0.] * len(pool)
    if method != 'lexical':
        scores, = await similarities(models, [query], pool)
    order = rankings(query, [w.text for w in pool], scores)[method]

    def locate(index):
        if index is None:
            return None
        span = pool[index]
        page = extracted[span.page - 1]
        span.verify(page)
        record = asdict(span)
        record.pop('previous')
        record.pop('following')
        if span.reader == 'rapidocr':
            record['frame'] = page.provenance['frame']
            record['lines'] = [line for line in page.provenance['spans']
                               if line['start'] < span.end and line['end'] > span.start]
        return record

    for index in order[:limit]:
        hit = pool[index]
        result['suggestions'].append(dict(passage=locate(index), previous=locate(hit.previous),
                                          following=locate(hit.following)))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('query')
    parser.add_argument('--ocr', action='store_true', help='Run RapidOCR on blank native pages')
    parser.add_argument('--method', choices=['dense', 'lexical', 'combined'], default='combined')
    args = parser.parse_args()
    report = asyncio.run(search(args.pdf.read_bytes(), args.query, LocalModels(),
                                recognize=args.ocr, method=args.method))
    print(json.dumps(report, indent=2, ensure_ascii=False))
