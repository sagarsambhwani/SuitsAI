"""Score matched Phase 30B subset: LFM3 1024 baseline vs controlled LFM3 2048 compare."""
from collections import Counter
import json
from pathlib import Path
import re

from benchmark.phase27c.pipeline import cite, decode, ingest
from benchmark.phase28 import engine

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
DATA = ROOT / 'data' / 'phase30b'
RULE_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
POLICY_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')


def parse_log_stats(log_path):
    txt = log_path.read_text(encoding='utf8', errors='replace')
    prompt_toks = [int(x) for x in re.findall(r'prompt eval time\s*=\s*[\d.]+\s*ms\s*/\s*(\d+)\s*tokens', txt)]
    eval_toks = [int(x) for x in re.findall(r'(?<!prompt )eval time\s*=\s*[\d.]+\s*ms\s*/\s*(\d+)\s*tokens', txt)]
    prompt_ms = [float(x) for x in re.findall(r'prompt eval time\s*=\s*([\d.]+)\s*ms', txt)]
    eval_ms = [float(x) for x in re.findall(r'(?<!prompt )eval time\s*=\s*([\d.]+)\s*ms', txt)]
    return prompt_toks, eval_toks, prompt_ms, eval_ms


def role_swap_check(item, rule_parts, policy_parts, rule_pages, policy_pages):
    """Detect obvious rule/policy role swap via token containment against the OTHER document."""
    def ov(q, text):
        qt = set(re.findall(r'[a-z0-9]{3,}', q.casefold()))
        tt = set(re.findall(r'[a-z0-9]{3,}', text.casefold()))
        return len(qt & tt) / max(1, len(qt)) if qt else 0.0

    r_txt = ' '.join(p['text'] for p in rule_parts)
    p_txt = ' '.join(p['text'] for p in policy_parts)
    all_r = ' '.join(rule_pages)
    all_p = ' '.join(policy_pages)
    rq = item.get('rule_quote', '')
    pq = item.get('policy_quote', '')
    # Check if rule_quote matches policy WAY better than rule, or policy_quote matches rule WAY better than policy
    r_in_r, r_in_p = ov(rq, r_txt), ov(rq, p_txt)
    p_in_p, p_in_r = ov(pq, p_txt), ov(pq, r_txt)
    swapped = False
    reasons = []
    if len(rq) >= 40 and r_in_p >= 0.75 and r_in_p - r_in_r >= 0.25:
        swapped = True
        reasons.append(f'rule_quote_is_policy({r_in_p:.2f}>{r_in_r:.2f})')
    elif len(rq) >= 40 and ov(rq, all_p) >= 0.80 and ov(rq, all_r) < 0.50:
        swapped = True
        reasons.append('rule_quote_from_policy_doc')
    if len(pq) >= 40 and p_in_r >= 0.75 and p_in_r - p_in_p >= 0.25:
        swapped = True
        reasons.append(f'policy_quote_is_rule({p_in_r:.2f}>{p_in_p:.2f})')
    elif len(pq) >= 40 and ov(pq, all_r) >= 0.80 and ov(pq, all_p) < 0.50:
        swapped = True
        reasons.append('policy_quote_from_rule_doc')
    return swapped, reasons


def eval_compare_run(label, cmp_items, rows_by_input, plan, rule_pages, policy_pages, tok_map=None):
    done = Counter()
    proposed = Counter()
    rule_q_ok = 0
    pol_q_ok = 0
    total_findings = 0
    swapped_count = 0
    naira_hits = 0
    invalid_calls = 0
    non_obl_false_gaps = 0
    per_call = []

    for sub in cmp_items:
        k = sub['input']
        r = rows_by_input[k]
        done[r['done_reason']] += 1
        w = plan['compare_queries'][k]['rule_window']
        sel = plan['compare_queries'][k]['policy_shortlist']
        parsed = engine.parse(r)
        if parsed is None:
            invalid_calls += 1
            per_call.append({
                'short': sub['short'],
                'category': sub['category'],
                'rule_page': sub['rule_page'],
                'done_reason': r['done_reason'],
                'valid_json': False,
                'findings_count': None,
                'tokens': tok_map.get(k) if tok_map else None,
                'raw_len': len(r.get('raw', '')),
                'items': [],
            })
            continue
        call_items = []
        for it in parsed:
            total_findings += 1
            proposed[it['status']] += 1
            rq_ok = cite(w, it['rule_quote'], rule_pages) is not None
            pq_ok = cite(sel, it['policy_quote'], policy_pages) is not None
            rule_q_ok += int(rq_ok)
            pol_q_ok += int(pq_ok)
            swapped, swap_why = role_swap_check(it, w, sel, rule_pages, policy_pages)
            swapped_count += int(swapped)
            if '\u20a6' in it['rule_quote'] or '\u20a6' in it['policy_quote'] or '\u20a6' in it['draft']:
                naira_hits += 1
            if sub['category'] == 'non_obligation' and it['status'] == 'gap':
                non_obl_false_gaps += 1
            call_items.append({
                'status': it['status'],
                'rule_quote_valid': rq_ok,
                'policy_quote_valid': pq_ok,
                'role_swapped': swapped,
                'swap_why': swap_why,
                'has_naira': '\u20a6' in (it['rule_quote'] + it['policy_quote'] + it['draft']),
                'rule_quote': it['rule_quote'][:140],
                'policy_quote': it['policy_quote'][:140],
                'reason': it['reason'][:160],
                'draft': it['draft'][:180],
            })
        per_call.append({
            'short': sub['short'],
            'category': sub['category'],
            'rule_page': sub['rule_page'],
            'done_reason': r['done_reason'],
            'valid_json': True,
            'findings_count': len(parsed),
            'tokens': tok_map.get(k) if tok_map else None,
            'raw_len': len(r.get('raw', '')),
            'items': call_items,
        })

    return {
        'label': label,
        'calls': len(cmp_items),
        'done_reasons': dict(done),
        'invalid_calls': invalid_calls,
        'truncation_rate': round(done.get('length', 0) / max(1, len(cmp_items)), 4),
        'total_findings': total_findings,
        'proposed_status': dict(proposed),
        'rule_quote_valid': f'{rule_q_ok}/{total_findings}',
        'policy_quote_valid': f'{pol_q_ok}/{total_findings}',
        'rule_quote_valid_rate': round(rule_q_ok / max(1, total_findings), 4),
        'policy_quote_valid_rate': round(pol_q_ok / max(1, total_findings), 4),
        'role_swapped_findings': swapped_count,
        'role_swap_rate': round(swapped_count / max(1, total_findings), 4),
        'naira_currency_corruptions': naira_hits,
        'non_obligation_false_gaps': non_obl_false_gaps,
        'per_call': per_call,
    }


def main():
    subset = json.loads((HERE / 'subset.json').read_text(encoding='utf8'))
    plan = json.loads((P30_DATA / 'plan_meta.json').read_text(encoding='utf8'))
    rule_pages = [p.text for p in ingest(RULE_PDF.name, RULE_PDF.read_bytes()).read()]
    policy_pages = [p.text for p in ingest(POLICY_PDF.name, POLICY_PDF.read_bytes()).read()]

    p30_rows_list = [json.loads(l) for l in (P30_DATA / '30-local.jsonl').read_bytes().splitlines()]
    p30_rows = {r['input']: r for r in p30_rows_list}
    p30_pt, p30_et, p30_pm, p30_em = parse_log_stats(P30_DATA / '30-local.log')
    p30_tok_map = {
        r['input']: {'in_tok': p30_pt[i], 'out_tok': p30_et[i], 'sec': round((p30_pm[i] + p30_em[i]) / 1000, 2)}
        for i, r in enumerate(p30_rows_list)
    }

    r2048_list = [json.loads(l) for l in (DATA / '30b-lfm3-2048-local.jsonl').read_bytes().splitlines()]
    r2048_rows = {r['input']: r for r in r2048_list}
    pt2, et2, pm2, em2 = parse_log_stats(DATA / '30b-lfm3-2048-local.log')
    tok_map_2048 = {
        r['input']: {'in_tok': pt2[i], 'out_tok': et2[i], 'sec': round((pm2[i] + em2[i]) / 1000, 2)}
        for i, r in enumerate(r2048_list)
    }

    # Score the 15 matched extraction windows (LFM3 Phase 30 baseline only — no 2048 run needed since 0 extraction calls truncated!).
    ext_items = [x for x in subset['items'] if x['stage'] in ('rule', 'policy')]
    ext_summary = {}
    for st, pages, wm in (('rule', rule_pages, plan['rule_windows']), ('policy', policy_pages, plan['policy_windows'])):
        sub_st = [x for x in ext_items if x['stage'] == st]
        raw_c, acc_c, rej_c = 0, 0, 0
        non_obl_emitted = 0
        cross_page_raw, cross_page_acc = 0, 0
        for x in sub_st:
            r = p30_rows[x['input']]
            parts = wm[x['input']]
            dec = decode(parts, r, pages)
            n_raw = len(dec)
            n_acc = sum(1 for d in dec if d is not None)
            raw_c += n_raw
            acc_c += n_acc
            rej_c += n_raw - n_acc
            if x['category'] == 'non_obligation':
                non_obl_emitted += n_raw
            if x['category'] == 'cross_page_duty':
                cross_page_raw += n_raw
                cross_page_acc += n_acc
        ext_summary[st] = {
            'windows': len(sub_st),
            'raw_items': raw_c,
            'accepted_items': acc_c,
            'rejected_items': rej_c,
            'accept_rate': round(acc_c / max(1, raw_c), 4),
            'non_obligation_raw_items': non_obl_emitted,
            'cross_page_raw_items': cross_page_raw,
            'cross_page_accepted_items': cross_page_acc,
        }

    cmp_items = [x for x in subset['items'] if x['stage'] == 'compare']
    s1024 = eval_compare_run('lfm3_1024_baseline', cmp_items, p30_rows, plan, rule_pages, policy_pages, p30_tok_map)
    s2048 = eval_compare_run('lfm3_2048_controlled', cmp_items, r2048_rows, plan, rule_pages, policy_pages, tok_map_2048)

    # Compute token/time totals for the 12 compare calls
    def agg_toks(tok_map, keys):
        return {
            'total_in_tok': sum(tok_map[k]['in_tok'] for k in keys),
            'total_out_tok': sum(tok_map[k]['out_tok'] for k in keys),
            'avg_out_tok': round(sum(tok_map[k]['out_tok'] for k in keys) / len(keys), 1),
            'total_server_sec': round(sum(tok_map[k]['sec'] for k in keys), 1),
            'avg_server_sec': round(sum(tok_map[k]['sec'] for k in keys) / len(keys), 2),
        }

    cmp_keys = [x['input'] for x in cmp_items]
    s1024['compute'] = agg_toks(p30_tok_map, cmp_keys)
    s2048['compute'] = agg_toks(tok_map_2048, cmp_keys)

    out = {
        'subset_counts': subset['counts'],
        'extraction_lfm3_baseline': ext_summary,
        'compare_lfm3_1024': s1024,
        'compare_lfm3_2048': s2048,
    }
    (HERE / 'results.json').write_text(json.dumps(out, indent=2), encoding='utf8')

    print('=== EXTRACTION SUBSET (LFM3 BASELINE, 0 TRUNCATIONS) ===')
    print(json.dumps(ext_summary, indent=2))
    for sc in (s1024, s2048):
        print(f"\n=== {sc['label'].upper()} ===")
        print({k: v for k, v in sc.items() if k != 'per_call'})
        for c in sc['per_call']:
            brief = [(i['status'], 'rQ=' + ('OK' if i['rule_quote_valid'] else 'XX'), 'pQ=' + ('OK' if i['policy_quote_valid'] else 'XX'), 'SWAP' if i['role_swapped'] else '', 'NGN' if i['has_naira'] else '') for i in c['items']]
            print(f"  {c['short']} p{c['rule_page']:02d} {c['category']:21s} dr={c['done_reason']:6s} valid={str(c['valid_json']):5s} tok={c['tokens']} -> {brief}")


if __name__ == '__main__':
    main()
