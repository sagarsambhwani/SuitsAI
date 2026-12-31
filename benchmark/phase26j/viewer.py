"""Build a private, offline drill-down from the audited traces."""
from pathlib import Path
import json
import sys

from .audit import HERE, read, report, require
from .engine import Trace, ARMS


def build(path):
    groups = read('traces.json')
    stats = report(groups)
    require(stats == read('results.json'), 'Invalid totals')
    for group, rows in groups.items():
        for case in rows:
            t = Trace(case['flags'], case['terms'])
            case['outcomes'] = {arm:[t.decide(v,arm) for v in case['votes'].values()]
                                for arm in ARMS}
    data = json.dumps(dict(groups=groups, stats=stats)).replace('<','\\u003c')
    template = (HERE/'viewer.html').read_text(encoding='utf8')
    with path.open('x', encoding='utf8') as f:
        f.write(template.replace('__DATA__',data))


if __name__ == '__main__':
    build(Path(sys.argv[1]))
