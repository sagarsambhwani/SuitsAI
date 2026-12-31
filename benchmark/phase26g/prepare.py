"""Extract every policy page once. Store separate reader locations locally."""
import json
from dataclasses import asdict
from pathlib import Path
from services.review.preservation import pages
from benchmark.phase26f.run import sources


def extract(name, raw, folder):
    with (folder/(name+'.pages')).open('x', encoding='utf8') as f:
        for page in pages(raw, recognize=True):
            print(json.dumps(asdict(page)), file=f, flush=True)
            print(name, page.number, page.reader, len(page.text), page.error, flush=True)


if __name__ == '__main__':
    import sys
    old = sources(Path(sys.argv[1]))
    from .run import SCANS
    for k in sys.argv[2:]:
        destination = Path('downloads') if k in SCANS else Path('downloads/native')
        destination.mkdir(exist_ok=True)
        extract(k, old[k] if k in old else Path('downloads', k+'.pdf').read_bytes(),
                destination)
