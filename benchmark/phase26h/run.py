"""Read-only search experiment. No ground truth enters ranking or the comparison prompt."""
import asyncio
from dataclasses import asdict, replace
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from pypdf import PdfReader
from benchmark.phase26f.audit import contains
from benchmark.phase26f.run import coords, digest, read as prior, require
from services.review.models import LocalModels
from services.review.preservation import lexical, pages, windows
from services.review.workflow import evaluate

HERE = Path(__file__).parent


def read(name):
    return json.loads((HERE/name).read_bytes())


def questions(master):
    require(digest(master.read_bytes()) == prior('sources.json')['master']['sha256'], 'RBI drift')
    pdf = PdfReader(master)
    def section(n, left, right=None):
        s = pdf.pages[n-1].extract_text()
        def index(marker, offset):
            m = re.search(r'\s*'.join(map(re.escape, marker.replace(' ', ''))), s[offset:])
            require(m, 'Missing rule delimiter '+marker)
            return offset+m.start()
        i = index(left, 0)
        end = index(right, i+len(left)) if right else len(s)
        return s[i:end].strip()
    calls = section(121,'445.') + '\n' + section(122,'anonymous calls','446.')
    result = dict(transfer=section(95,'344.','345.'), security=section(94,'340.','A.6'),
                  access=section(95,'342.','343.'), interference=section(94,'341.'),
                  interest=section(102,'Further, it shall be ensured','(iii)'), calls=calls)
    require(all(30 < len(q) <= 1400 for q in result.values()), 'Rule length')
    return result


@lru_cache(maxsize=5)
def extract(folder, key):
    raw = (folder/(key+'.pdf')).read_bytes()
    require(digest(raw) == read('sources.json')[key]['sha256'], 'Policy drift')
    result = tuple(pages(raw))
    require(result and all(not p.error for p in result), 'Unreadable page')
    return result


def variant(source, kind):
    if kind == 'original':
        return source
    require(kind in ('omit','extend') and len(source) == 3, 'Bad control')
    pat = re.compile(r'\b21(?=\s+days\b)', re.I)
    require([len(pat.findall(p.text)) for p in source] == [0,0,1], 'Nonunique deadline')
    texts = [p.text for p in source[:2]]
    if kind == 'extend':
        texts.append(pat.sub('30', source[2].text))
    identity = digest(json.dumps([kind, source[0].digest, texts]).encode())
    return tuple(replace(p, text=t, reader='synthetic', digest=identity)
                 for p,t in zip(source[:len(texts)], texts, strict=True))


def search(query, pool):
    scores = list(lexical(query, [w.text for w in pool]))
    return [pool[i] for i in sorted(range(len(pool)), key=scores.__getitem__, reverse=True)
            if scores[i] > 0][:3]


def prepared(folder, master):
    rules = questions(master)
    for i, (key, topic, kind, expected, target, anchors) in enumerate(read('cases.json'), 1):
        query = rules[topic]
        source = variant(extract(folder, key), kind)
        pool = windows(source)
        top = search(query, pool)
        def hit(w):
            return w.page == target and contains(w.text, anchors)
        for w in top:
            w.verify(source[w.page-1])
        ref = next((w for w in pool if hit(w)), None)
        info = dict(case=i, key=key, topic=topic, kind=kind, query=digest(query.encode()),
                    candidates=len(pool), eligible=ref is not None,
                    top=[dict(**coords(w), hit=hit(w)) for w in top])
        tests = {'first': top[0] if top else None}
        if ref and not (top and hit(top[0])):
            tests['diagnostic'] = ref
        yield info, query, tests


def workflow(query, passage, opinion):
    return asdict(evaluate(SimpleNamespace(text=query), passage, opinion))


async def run(folder, master, output):
    models = LocalModels()
    cases = list(prepared(folder, master))
    with output.open('x', encoding='utf8') as stream:
        for info, query, tests in cases:
            for arm, span in tests.items():
                row = dict(info, arm=arm, model=models.model, passage=coords(span) if span else None)
                if span:
                    try:
                        opinion = await models.compare(query, span.text)
                        row['opinion'] = opinion.model_dump()
                        row['workflow'] = workflow(query, span, opinion)
                    except Exception as exc:
                        row['error'] = type(exc).__name__
                print(json.dumps(row), file=stream, flush=True)
                print(info['case'], arm, row.get('error','recorded'), flush=True)


if __name__ == '__main__':
    asyncio.run(run(*(Path(arg) for arg in sys.argv[1:])))
