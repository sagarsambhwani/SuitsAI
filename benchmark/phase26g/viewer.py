"""Create an offline audit viewer next to the downloaded fresh PDFs."""
from pathlib import Path
import json
import sys
import os

from .audit import evaluate
from .run import HERE, inputs, read, require, digest


def build(folder, dest):
    records = read('results.json')
    keys = list(dict.fromkeys(row['key'] for row in records))
    require(evaluate(folder, read('scores.json'), keys) == records, 'Archive changed')
    def url(f):
        try:
            return Path(os.path.relpath(f.resolve(), dest.parent.resolve())).as_posix()
        except ValueError:
            return f.resolve().as_uri()
    sources = read('sources.json')
    cases = []
    for name, doc, refs, queries in inputs(folder, keys):
        for ref, question in zip(refs, queries, strict=True):
            row = records[len(cases)]
            require(row['key'] == name, 'Unexpected case')
            row.update(rule=question, rule_page=ref[1], anchors=ref[5], fresh=name in sources,
                       pdf=url((Path('downloads') if name in sources else folder)/(name+'.pdf')))
            for arm in row['methods'].values():
                for hit in arm['top']:
                    page = doc.pages[hit['page']-1]
                    start = hit['start']
                    end = start + hit['length']
                    snippet = page.text[start:end]
                    require(digest(snippet.encode()) == hit['hash'], 'Source changed')
                    hit.update(text=snippet, before=page.text[max(0,start-320):start],
                               after=page.text[end:end+320])
            cases.append(row)
    blob = json.dumps(dict(cases=cases, master=url(folder/'master.pdf'))).replace('<', '\\u003c')
    template = (HERE/'viewer.html').read_text(encoding='utf8')
    with dest.open('x', encoding='utf8') as f:
        f.write(template.replace('__DATA__', blob))


if __name__ == '__main__':
    build(Path(sys.argv[1]), Path(sys.argv[2]))
