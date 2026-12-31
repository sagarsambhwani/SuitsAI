"""Local inspection of frozen inputs, including explicit synthetic labels."""
import json
from pathlib import Path
import sys
from html import escape as e
from .audit import audit
from .run import HERE, prepared, read

def build(folder, master, path):
    rows = [json.loads(s) for s in (HERE/'responses.jsonl').read_bytes().splitlines()]
    if audit(rows, (folder,master)) != read('results.json'):
        raise ValueError('Unverified archive')
    body = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Evidence and decisions</title>
<style>
body{font:16px/1.55 system-ui;background:#f4f7fb;color:#132d42;max-width:1000px;margin:auto;padding:24px}
h1{line-height:1.15}details{background:white;padding:16px;margin:12px 0;border:1px solid #d6e1eb;border-radius:12px}
summary{cursor:pointer;display:flex;gap:10px;flex-wrap:wrap;justify-content:space-between}
small{color:#455967}strong{color:#ad421e}article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px}
p{overflow-wrap:anywhere}section p{font:17px/1.55 Georgia,serif}a{color:#1854a4}
</style><small>VOYAGER AI · PHASE 26H</small><h1>What did the model see?</h1>
<p>14 first choices · 6 of 10 complete evidence matches · 0 of 3 conflicts flagged</p>
<p>Open a case to compare the exact inputs. Expectations are provisional. Synthetic changes exist only in this experiment. Document links always open the original files.</p>''']
    answers = iter(rows)
    for info, rule, tests in prepared(folder,master):
        i = info['case']
        key,topic,kind,label,page,anchors = read('cases.json')[i-1]
        tag = dict(original='Original', omit='Synthetic · page 3 withheld',
                   extend='Synthetic · deadline changed to 30 days')[kind]
        top = info['top']
        match = 'Evidence absent by design' if not page else (
            'Complete hit' if top and top[0]['hit'] else 'Strict miss')
        body.append(f'<details><summary><b>{i:02} · {e(key.upper())} · {e(topic)}</b>'
                    f'<span>{tag}</span><span>{match}</span></summary>'
                    f'<p>Expected <b>{label}</b> · Reference page {page or "none"} · '
                    f'<a href="{(folder/(key+".pdf")).resolve().as_uri()}" target="_blank" rel="noopener">Original PDF</a></p>')
        if anchors:
            body.append('<p>Required phrases · '+e(' / '.join(anchors))+'</p>')
        for arm,w in tests.items():
            r = next(answers)
            body.append(f'<article><section><b>RBI excerpt</b><p>{e(rule)}</p></section>'
                        f'<section><b>{arm.title()} · p. {w.page}</b><p>{e(w.text)}</p></section></article>'
                        f'<p>Model · <strong>{e(r["opinion"]["relation"])}</strong> · {e(r["opinion"]["reason"])}</p>'
                        f'<p>Review · {e(r["workflow"]["status"])} · '
                        f'{e(" ".join(r["workflow"]["reasons"]))}</p>')
        body.append('</details>')
    with path.open('x',encoding='utf8') as out:
        out.write(''.join(body)+'</html>')


if __name__ == '__main__':
    build(*(Path(p) for p in sys.argv[1:]))
