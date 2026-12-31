"""Run the default review services with preselected rule coordinates and an in-memory sink."""
import asyncio
import hashlib
import json
from pathlib import Path
import re
import sys

from services.review.documents import ingest
from services.review.models import LocalModels
from services.review.search import rank
from services.review.workflow import Citation, review

HERE = Path(__file__).parent


def read(name):
    return json.loads((HERE / name).read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sources(folder):
    result = {}
    for k, meta in read('sources.json').items():
        b = (folder / (k + '.pdf')).read_bytes()
        require(digest(b) == meta['sha256'], 'Source changed: ' + k)
        result[k] = b
    return result


def select(doc, page, num, end):
    text = doc.read()[page-1].text
    start = re.search(r'\b' + str(num) + r'\s*\.', text)
    require(start, 'Missing paragraph')
    i = start.start()
    j = len(text)
    if end:
        stop = re.search(r'\s*'.join(re.escape(c) for c in end if not c.isspace()), text[i:])
        require(stop, 'Missing end marker')
        j = i + stop.start()
    return Citation(doc.id, doc.digest, page, i, text[i:j].rstrip())


def coords(c):
    return dict(page=c.page, start=c.start, length=len(c.text), hash=digest(c.text.encode()))


class Sink:
    def __init__(self, *docs):
        self.docs = {d.id: d for d in docs}

    async def get(self, typ, key):
        return self.docs[key]

    def add(self, event):
        self.event = event

    async def flush(self):
        pass


async def run(folder, output):
    data = sources(folder)
    master = ingest('master.pdf', data['master'])
    models = LocalModels()
    names = [models.embedder, models.model]
    tags = (await models.call('show', model=models.model))['details']
    require(tags, 'Model unavailable')
    refs = read('references.json')
    rules = {k: select(master, p, n, end) for k, p, n, end, *_ in refs}
    with output.open('x', encoding='utf8') as stream:
        for k, rule in rules.items():
            row = dict(id=k, rule=coords(rule), models=names, stage='ingest')
            try:
                doc = ingest(k+'.pdf', data[k])
                row.update(stage='rank', pages=len(doc.read()))
                hits = await rank(models, rule.text, doc)
                row['hits'] = [dict(**coords(h), similarity=score) for score, h in hits]
                if hits:
                    h = hits[0][1]
                    policy = Citation(doc.id, doc.digest, h.page, h.start, h.text)
                    row.update(stage='review')
                    result = await review(Sink(master, doc), models, 'benchmark', rule, policy)
                    row.update(stage='done', finding=result['finding'], opinion=result['opinion'])
                else:
                    row.update(stage='empty')
            except Exception as exc:
                row.update(error=type(exc).__name__, message=str(exc)[:160])
            print(json.dumps(row), file=stream, flush=True)
            print(k, row['stage'], row.get('message', row.get('finding')), flush=True)


if __name__ == '__main__':
    asyncio.run(run(Path(sys.argv[1]), Path(sys.argv[2])))
