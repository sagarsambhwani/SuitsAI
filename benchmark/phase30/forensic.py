"""Deep forensic audit of Phase 30 failures (read-only against data/phase30)."""
from collections import Counter
import json
from pathlib import Path
import re

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = ROOT / 'data' / 'phase30'

from benchmark.phase27c.pipeline import ingest, cite, decode
from benchmark.phase28 import engine

labels = json.loads((HERE / 'labels.json').read_text(encoding='utf8'))
plan = json.loads((DATA / 'plan_meta.json').read_text(encoding='utf8'))
raw_rev = json.loads((DATA / 'review_unguarded.json').read_text(encoding='utf8'))
grd_rev = json.loads((DATA / 'review.json').read_text(encoding='utf8'))
analysis = json.loads((DATA / 'analysis.json').read_text(encoding='utf8'))

rule_pdf = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
policy_pdf = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')
rule_pages = [p.text for p in ingest(rule_pdf.name, rule_pdf.read_bytes()).read()]
policy_pages = [p.text for p in ingest(policy_pdf.name, policy_pdf.read_bytes()).read()]

rows = [json.loads(l) for l in (DATA / '30-local.jsonl').read_bytes().splitlines()]
rows_by_input = {r['input']: r for r in rows}

# 1. Check why extraction items were rejected (rule & policy).
for side, pages, win_map in (('rule', rule_pages, plan['rule_windows']), ('policy', policy_pages, plan['policy_windows'])):
    total_raw_items = 0
    accepted_items = 0
    reject_reasons = Counter()
    for r in rows:
        if r['stage'] != side:
            continue
        parts = win_map[r['input']]
        obj = json.loads(r['raw'])
        items = obj.get('obligations', obj.get('duties', obj.get('items', [])))
        if not items and isinstance(obj, dict):
            # detect list key
            for v in obj.values():
                if isinstance(v, list):
                    items = v
                    break
        total_raw_items += len(items)
        for it in items:
            # emulate decode check reason
            bad = []
            for k, v in it.items():
                if k == 'action' or (isinstance(v, str) and v.strip()):
                    if isinstance(v, str) and v.strip():
                        c = cite(parts, v, pages)
                        if c is None:
                            bad.append(f'{k}_cite_fail')
            if not bad:
                accepted_items += 1
            else:
                for b in bad:
                    reject_reasons[b] += 1
    print(f'=== EXTRACTION {side.upper()} === raw_items={total_raw_items} approx_accepted={accepted_items} reject_field_hits={dict(reject_reasons.most_common())}')

# 2. Check sample rejected extraction items to understand exact failure mode.
print('\n=== SAMPLE EXTRACTION REJECTION (rule) ===')
shown = 0
for r in rows:
    if r['stage'] != 'rule':
        continue
    parts = plan['rule_windows'][r['input']]
    obj = json.loads(r['raw'])
    for v in obj.values():
        if isinstance(v, list):
            for it in v:
                if shown >= 3:
                    break
                act = it.get('action', '')
                if act and cite(parts, act, rule_pages) is None:
                    print(f"page={[p['page'] for p in parts]} action={act!r}")
                    # check if normalized whitespace matches
                    txt = ' '.join(p['text'] for p in parts)
                    in_ws = ' '.join(act.split()) in ' '.join(txt.split())
                    print(f"  in_ws_collapsed={in_ws} len={len(act)} keys={list(it.keys())}")
                    shown += 1
    if shown >= 3:
        break

# 3. Inspect compare truncation stats by page & raw content!
cmp_by_page = {}
for k, q in plan['compare_queries'].items():
    p = q['rule_window'][0]['page']
    r = rows_by_input[k]
    d = cmp_by_page.setdefault(p, Counter())
    d[r['done_reason']] += 1
print('\n=== COMPARE DONE_REASON BY RULE PAGE ===')
for p in sorted(cmp_by_page):
    print(f'  page {p:2d}: {dict(cmp_by_page[p])}')

# 4. Inspect why quote citations failed on the 49 emitted findings (ws? truncation? wrong side? invented?)
q_fail = Counter()
for i, f in enumerate(grd_rev['findings']):
    r = rows_by_input[f['input']]
    raw_items = json.loads(r['raw'])['findings']
    # locate matching raw item heuristically by reason
    match = next((x for x in raw_items if x['reason'] == f['reason']), None)
    if not match:
        continue
    w = plan['compare_queries'][f['input']]['rule_window']
    sel = plan['compare_queries'][f['input']]['policy_shortlist']
    for side, parts, pages in (('rule', w, rule_pages), ('policy', sel, policy_pages)):
        if f['quotes'][side] is None:
            qtxt = match[side + '_quote']
            if not qtxt.strip():
                q_fail[side + '_empty'] += 1
            else:
                all_ws = ' '.join(p['text'] for p in parts)
                all_doc_ws = ' '.join(pages)
                if ' '.join(qtxt.split()) in ' '.join(all_ws.split()):
                    q_fail[side + '_ambiguous_or_cross_passage'] += 1
                elif ' '.join(qtxt.split()) in ' '.join(all_doc_ws.split()):
                    q_fail[side + '_found_outside_window_in_doc'] += 1
                else:
                    # check rough word overlap
                    qt = set(re.findall(r'\w{3,}', qtxt.casefold()))
                    pt = set(re.findall(r'\w{3,}', all_ws.casefold()))
                    ov = len(qt & pt) / max(1, len(qt))
                    if ov >= 0.8:
                        q_fail[side + '_near_verbatim_>=80pct'] += 1
                    else:
                        q_fail[side + '_paraphrased_or_wrong_<80pct'] += 1
print('\n=== QUOTE FAILURE BREAKDOWN (49 FINDINGS) ===')
print(dict(q_fail.most_common()))

# 5. Inspect all 49 findings compactly (page, proposed, reason, rule_quote prefix, policy_quote prefix, draft prefix).
print('\n=== ALL 49 EMITTED FINDINGS (FROM 23 VALID COMPARE CALLS) ===')
for i, f in enumerate(grd_rev['findings']):
    r = rows_by_input[f['input']]
    raw_items = json.loads(r['raw'])['findings']
    match = next((x for x in raw_items if x['reason'] == f['reason']), {})
    print(f"[{i:02d}] p{f['page']:02d} prop={f['proposed']:12s} rQ={'OK' if f['quotes']['rule'] else 'XX'} pQ={'OK' if f['quotes']['policy'] else 'XX'} rL={f['links']['rule']} pL={f['links']['policy']}")
    print(f"     rule:   {match.get('rule_quote','')[:110]!r}")
    print(f"     policy: {match.get('policy_quote','')[:110]!r}")
    print(f"     reason: {f['reason'][:120]!r}")
    if f['proposed'] == 'gap':
        print(f"     draft:  {match.get('draft','')[:110]!r}")

# 6. Check the 4 key numeric/term gap obligations (OBL-01..04) across ALL compare calls (including truncated raw strings!).
print('\n=== OBL-01..04 RAW TEXT PRESENCE IN COMPARE OUTPUTS ===')
keys = {
    'OBL-01': ('76M', ['five calendar', '3 working', 'three working', 'third-party breach', 'third party breach']),
    'OBL-02': ('76Q', ['45 calendar', '60 calendar', '90 days', 'resolution']),
    'OBL-03': ('76R', ['shadow reversal', 'shadow credit', '8 working', '85 working', 'credit card']),
    'OBL-04': ('76N/76T', ['85 per cent', '25,000', '50,000', 'compensation', '100%']),
}
for oid, (cl, terms) in keys.items():
    hits = []
    for k, q in plan['compare_queries'].items():
        p = q['rule_window'][0]['page']
        r = rows_by_input[k]
        raw_l = r['raw'].casefold()
        found = [t for t in terms if t.casefold() in raw_l]
        if found and (p in (6, 7, 8) or len(found) >= 2):
            hits.append((k[:8], p, r['done_reason'], found))
    print(f"{oid} ({cl}): {hits}")
