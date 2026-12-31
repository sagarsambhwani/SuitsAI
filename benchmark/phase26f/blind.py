"""Prepare a local packet with neither reference judgments nor model outputs."""
import json
from pathlib import Path
import sys

from .run import HERE, digest, read, require, sources


def make(folder):
    data = sources(folder)
    cases = []
    for k, page, para, *_ in read('references.json'):
        cases.append(dict(policy=k, sha256=digest(data[k]), page=page, paragraph=para))
    packet = dict(master=digest(data['master']), cases=cases)
    template = (HERE/'review.html').read_text(encoding='utf8')
    with (folder/'review.html').open('x', encoding='utf8') as out:
        out.write(template.replace('__PACKET__', json.dumps(packet)))


def load_review(path):
    r = json.loads(path.read_bytes())
    require(r['reviewer'].strip(), 'Missing reviewer')
    src = read('sources.json')
    require(r['master'] == src['master']['sha256'], 'Wrong RBI source')
    refs = read('references.json')
    for ans, (key, page, para, *_) in zip(r['cases'], refs, strict=True):
        require((ans['policy'], ans['page'], ans['paragraph'], ans['sha256']) ==
                (key, page, para, src[key]['sha256']), 'Wrong source')
        require(ans['decision'] in ('match', 'gap', 'uncertain'), 'Unknown decision')
        require(ans['basis'].strip(), 'Missing justification')
        require(type(ans['policyPage']) is int and 1 <= ans['policyPage'] <= src[key]['pages'],
                'Invalid evidence page')
    return r


def reconcile(first, second):
    require(first['reviewer'].strip().casefold() != second['reviewer'].strip().casefold(),
            'Need distinct reviewers')
    return {a['policy']: a['decision'] if (a['decision'], a['policyPage']) ==
            (b['decision'], b['policyPage']) else 'disputed'
            for a, b in zip(first['cases'], second['cases'], strict=True)}


if __name__ == '__main__':
    if len(sys.argv) == 2:
        make(Path(sys.argv[1]))
    else:
        print(reconcile(*(load_review(Path(p)) for p in sys.argv[1:])))
