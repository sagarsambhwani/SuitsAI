"""Paired ranking experiment. The ranker receives no expected pages or anchors."""
import asyncio
import json
from pathlib import Path
import sys

from pypdf import PdfReader

from benchmark.phase26f.run import digest, read as old, require, select
from services.review.models import LocalModels
from services.review.preservation import EvidencePage, similarities, windows
from services.review.scope import candidates

HERE = Path(__file__).parent
SCANS = ('central', 'comp')


def read(file):
    return json.loads((HERE/file).read_bytes())


def references():
    prior = [[k, p, n, end, target, anchors]
             for k, p, n, end, target, _, anchors, _ in old('references.json')]
    return prior + read('fresh.json')


class Document:
    def __init__(self, folder, key):
        source = {**old('sources.json'), **read('sources.json')}[key]
        raw = (folder/(key+'.pdf')).read_bytes()
        self.digest = self.id = digest(raw)
        require(self.digest == source['sha256'], 'Source drift')
        cache = Path('downloads') if key in SCANS else Path('downloads/native')
        self.pages = [EvidencePage(**json.loads(s))
                      for s in (cache/(key+'.pages')).read_bytes().splitlines()]
        require(len(self.pages) == len(PdfReader(folder/(key+'.pdf')).pages), 'Page count changed')
        for i, page in enumerate(self.pages, 1):
            require((page.number, page.digest) == (i, self.digest), 'Mixed pages')
            if page.reader == 'rapidocr' and not page.error:
                require(page.provenance['sha256'] == digest(page.text.encode()), 'OCR drift')

    def read(self):
        return self.pages


def fingerprint(pages):
    return digest(json.dumps([vars(p) for p in pages], sort_keys=True).encode())


def inputs(old_folder, keys):
    master = Document(old_folder, 'master')
    fresh = read('sources.json')
    for key in keys:
        doc = Document(Path('downloads') if key in fresh else old_folder, key)
        refs = [r for r in references() if r[0] == key]
        queries = [select(master, p, n, end).text for _, p, n, end, *_ in refs]
        yield key, doc, refs, queries


async def run(folder, keys):
    models = LocalModels()
    for k, doc, refs, queries in inputs(folder, keys):
        pool = windows(doc.read())
        print(k, len(pool), 'windows', flush=True)
        out = dict(key=k, pages=fingerprint(doc.read()), model=models.embedder,
                   queries=[digest(q.encode()) for q in queries])
        with Path('downloads', k+'.scores').open('x', encoding='utf8') as stream:
            out['scores'] = await similarities(models, queries, pool)
            if k in read('sources.json'):
                out['default'] = []
                for query in queries:
                    spans = list(candidates(doc, query))
                    require(len(spans) <= 1200 and all(not p.error for p in doc.read()),
                            'Original pipeline rejects this document')
                    out['default'].append((await similarities(models, [query], spans))[0])
            print(json.dumps(out), file=stream)
        print('recorded', k, flush=True)


if __name__ == '__main__':
    asyncio.run(run(Path(sys.argv[1]), sys.argv[2:]))
