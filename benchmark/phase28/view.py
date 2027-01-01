"""Self-contained review export. All source and generated text is escaped."""
from html import escape as esc

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#16253b;font:16px/1.55 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:40px 24px 80px}header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid #cbd6e2;padding-bottom:18px}b{color:#17479e}h1,h2,h3{letter-spacing:-.03em;margin:.5em 0}
h1{font-size:clamp(28px,5vw,46px);line-height:1.15}small,summary,.muted{color:#536680}small{font-weight:650;letter-spacing:.03em}
article{background:white;border:1px solid #d8e1ec;border-radius:14px;margin:16px 0;padding:24px;break-inside:avoid}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:16px}
section{margin-top:42px}.box{background:#f4f7fc;padding:16px;border-radius:9px;overflow-wrap:anywhere}
.badge{font-size:13px;font-weight:700;padding:5px 12px;border-radius:18px;color:#5c4187;background:#f2ecfc}
.gap{color:#9c2a21;background:#ffebe8}.aligned{background:#dcf6ef;color:#11644c}.review{color:#865115;background:#fff0cf}
blockquote{margin:9px 0;white-space:pre-wrap}details{margin-top:14px;overflow-wrap:anywhere}summary{cursor:pointer}
.draft{background:#edf5ff;border-left:3px solid #2766cd;padding:16px;margin-top:18px}
p,li{overflow-wrap:anywhere}a{color:#164fba}footer{margin-top:36px}
@media(max-width:600px){main{padding:20px 12px}article{padding:15px}}@media print{body{background:white}main{padding:0}}
"""


def label(value):
    return {'review':'Needs review','gap':'Potential gap','aligned':'Appears aligned',
            'insufficient':'Insufficient evidence'}[value]


def quote(title,q):
    if not q:
        return f'<div class="box"><small>{title}</small><p>No unique quote verified.</p></div>'
    return (f'<div class="box"><small>{title} ? p. {q["page"]} ? {q["start"]}?{q["end"]}</small>'
            f'<blockquote>{esc(q["text"])}</blockquote></div>')


def card(f):
    status = f['status']
    title = f'<div class="row"><span class="badge {status}">{label(status)}</span>'
    title += f'<small>Rule page {f["page"]}</small></div>'
    notes = ''
    if f['flags']:
        notes = '<p><strong>Checks requiring review</strong></p><ul>'+''.join(
            f'<li>{esc(x)}</li>' for x in f['flags'])+'</ul>'
    draft = ''
    if f['draft']:
        draft = '<div class="draft"><b>Suggested wording ? approval required</b><br>'+esc(f['draft'])+'</div>'
    evidence = ''.join(quote(k.title(),q) for k,q in f['quotes'].items())
    return (f'<article>{title}<p><small>Model rationale</small><br>{esc(f["reason"])}</p>'
            f'<div class="grid">{evidence}</div>{notes}{draft}</article>')


def section(title,result,links=()):
    body = f'<section><h2>{esc(title)}</h2>'
    for side in ('rule','policy'):
        ext = result[side]
        body += (f'<div class="muted">{side.title()} ? {ext["covered_pages"]}/{ext["pages"]} pages covered'
                 f' ? {ext["selected"]} windows ? {len(ext["sites"])} action locations'
                 f' ? {len(ext["rejected"])} rejected proposals ? {ext["disagreements"]} overlaps or variants</div>')
    blocked = [f for f in result['findings'] if f['flags']]
    for f in result['findings']:
        if not f['flags']:
            body += card(f)
    if blocked:
        body += ('<details'+(' open' if len(blocked)==len(result['findings']) else '')+'>'
                 f'<summary>{len(blocked)} held for review ? show evidence and reasons</summary>'
                 +''.join(card(f) for f in blocked)+'</details>')
    for t in result['comparisons']:
        if not t['count']:
            reason = 'Invalid comparison response' if t['count'] is None else 'No findings returned'
            body += f'<article>{reason} on rule page {t["page"]}. Review the original text.</article>'
    if result['uncovered']:
        body += '<h3>Extracted actions without a retained finding</h3>'
        for i in result['uncovered']:
            body += quote('Rule',result['rule']['sites'][i]['action'])
    body += '<details><summary>Document fingerprints and source references</summary>'
    for side in ('rule','policy'):
        body += f'<p>{side.title()} ? SHA-256<br><code>{result[side]["source"]}</code></p>'
    for i,url in enumerate(links):
        if url.startswith('https://'):
            body += f'<p><a href="{esc(url)}">{"Regulation" if i==0 else "Bank excerpt"} source</a></p>'
    return body+'</details></section>'


def page(sections,model,trial=False):
    note = ('Evaluation only. Generated PDFs use fictional clauses or explicitly marked excerpts. '
            'Page numbers refer to these fixtures. ' if trial else '')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"><title>VoyagerAI ? Policy review</title>'
            f'<style>{STYLE}</style><main><header><b>VoyagerAI</b><small>{esc(model)} ? Human review required</small>'
            f'</header><h1>Policy review</h1><p>{note}This report compares written clauses. '
            'It cannot establish applicability, effective dates or operational compliance. '
            'Coverage measures processed text, not duty recall. Check the full sources before acting.</p>'
            +''.join(sections)+'<footer class="muted">Draft only ? No policy changes applied</footer></main></html>')
