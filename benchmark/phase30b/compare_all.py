"""Unified side-by-side scorecard across all Phase 30B models."""
from collections import Counter
import json
from pathlib import Path

from benchmark.phase27c.pipeline import FIELDS, cite, decode, ingest
from benchmark.phase30b.classify_rejections import classify_field, primary_bucket
from benchmark.phase30b.score import eval_compare_run, parse_log_stats

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
DATA = ROOT / 'data' / 'phase30b'
RULE_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
POLICY_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')


def score_extraction(ext_items, rows_by_input, plan, rule_pages, policy_pages):
    res = {}
    rej_buckets = Counter()
    field_causes = Counter()
    actor_fail_action_ok = 0
    for st, pages, wm in (('rule', rule_pages, plan['rule_windows']), ('policy', policy_pages, plan['policy_windows'])):
        sub = [x for x in ext_items if x['stage'] == st and x['input'] in rows_by_input]
        raw_c = acc_c = rej_c = non_obl_raw = non_obl_empty = xp_raw = xp_acc = valid_w = 0
        for x in sub:
            r = rows_by_input[x['input']]
            if r.get('status', 200) != 200:
                continue
            dec = decode(wm[x['input']], r, pages)
            if dec is None:
                continue
            valid_w += 1
            data = json.loads(r['raw'])
            for item, d in zip(data['duties'], dec, strict=True):
                raw_c += 1
                if d is not None:
                    acc_c += 1
                else:
                    rej_c += 1
                    causes = [
                        (f, *classify_field(wm[x['input']], item[f], pages, f))
                        for f in FIELDS if item[f].strip() and cite(wm[x['input']], item[f], pages) is None
                    ]
                    rej_buckets[primary_bucket(causes)] += 1
                    for f, s, _ in causes:
                        field_causes[f'{f}:{s}'] += 1
                    fnames = {f for f, _, _ in causes}
                    if 'actor' in fnames and 'action' not in fnames:
                        actor_fail_action_ok += 1
            if x['category'] == 'non_obligation':
                non_obl_raw += len(dec)
                if len(dec) == 0:
                    non_obl_empty += 1
            if x['category'] == 'cross_page_duty':
                xp_raw += len(dec)
                xp_acc += sum(1 for d in dec if d is not None)
        res[st] = {
            'windows': len(sub), 'valid_windows': valid_w,
            'raw_items': raw_c, 'accepted_items': acc_c, 'rejected_items': rej_c,
            'accept_rate': round(acc_c / max(1, raw_c), 4),
            'non_obligation_raw_items': non_obl_raw,
            'non_obligation_clean_empty': non_obl_empty,
            'cross_page_raw': xp_raw, 'cross_page_accepted': xp_acc,
        }
    res['rejection_buckets'] = dict(rej_buckets)
    res['actor_failed_while_action_valid'] = actor_fail_action_ok
    res['top_field_causes'] = dict(field_causes.most_common(8))
    return res


def main():
    subset = json.loads((HERE / 'subset.json').read_text(encoding='utf8'))
    plan = json.loads((P30_DATA / 'plan_meta.json').read_text(encoding='utf8'))
    rule_pages = [p.text for p in ingest(RULE_PDF.name, RULE_PDF.read_bytes()).read()]
    policy_pages = [p.text for p in ingest(POLICY_PDF.name, POLICY_PDF.read_bytes()).read()]
    ext_items = [x for x in subset['items'] if x['stage'] in ('rule', 'policy')]
    cmp_items = [x for x in subset['items'] if x['stage'] == 'compare']

    # Load all archives
    def load_jsonl(p):
        lst = [json.loads(l) for l in p.read_bytes().splitlines()]
        return lst, {r['input']: r for r in lst}

    p30_list, p30_rows = load_jsonl(P30_DATA / '30-local.jsonl')
    p30_pt, p30_et, p30_pm, p30_em = parse_log_stats(P30_DATA / '30-local.log')
    p30_tok = {r['input']: {'in_tok': p30_pt[i], 'out_tok': p30_et[i], 'rs_tok': 0, 'sec': round((p30_pm[i] + p30_em[i]) / 1000, 2)} for i, r in enumerate(p30_list)}

    l2048_list, l2048_rows = load_jsonl(DATA / '30b-lfm3-2048-local.jsonl')
    l2_pt, l2_et, l2_pm, l2_em = parse_log_stats(DATA / '30b-lfm3-2048-local.log')
    l2_tok = {r['input']: {'in_tok': l2_pt[i], 'out_tok': l2_et[i], 'rs_tok': 0, 'sec': round((l2_pm[i] + l2_em[i]) / 1000, 2)} for i, r in enumerate(l2048_list)}

    l16_list, l16_rows = load_jsonl(DATA / '30b-lfm3-16k-local.jsonl')
    l16_tok = {r['input']: {'in_tok': r.get('prompt_tokens') or 0, 'out_tok': r.get('completion_tokens') or 0, 'rs_tok': 0, 'sec': r.get('elapsed') or 0} for r in l16_list}

    groq_list, groq_rows = load_jsonl(DATA / '30b-groq-gpt-oss-120b.jsonl')
    groq_tok = {r['input']: {'in_tok': r.get('prompt_tokens') or 0, 'out_tok': r.get('completion_tokens') or 0, 'rs_tok': r.get('reasoning_tokens') or 0, 'sec': r.get('elapsed') or 0} for r in groq_list}

    gem_list, gem_rows = load_jsonl(DATA / '30b-gemini-gemini-3.1-flash-lite.jsonl')
    gem_tok = {r['input']: {'in_tok': r.get('prompt_tokens') or 0, 'out_tok': r.get('completion_tokens') or 0, 'rs_tok': r.get('reasoning_tokens') or 0, 'sec': r.get('elapsed') or 0} for r in gem_list}

    hyd_path = DATA / '30b-gemini-gemini-4-hydrogen.jsonl'
    hyd_list, hyd_rows = load_jsonl(hyd_path) if hyd_path.exists() else ([], {})

    def agg(tok_map, keys):
        return {
            'in_tok': sum(tok_map[k]['in_tok'] for k in keys),
            'out_tok': sum(tok_map[k]['out_tok'] for k in keys),
            'rs_tok': sum(tok_map[k]['rs_tok'] for k in keys),
            'sum_sec': round(sum(tok_map[k]['sec'] for k in keys), 2),
            'avg_sec': round(sum(tok_map[k]['sec'] for k in keys) / max(1, len(keys)), 2),
        }

    cmp_keys = [x['input'] for x in cmp_items]
    all_keys = [x['input'] for x in subset['items']]
    l16_items = [x for x in cmp_items if x['input'] in l16_rows]

    out = {
        'subset_counts': subset['counts'],
        'models': {
            'lfm3_1024': {
                'extraction': score_extraction(ext_items, p30_rows, plan, rule_pages, policy_pages),
                'compare': eval_compare_run('lfm3_1024', cmp_items, p30_rows, plan, rule_pages, policy_pages, p30_tok),
                'compute_compare': agg(p30_tok, cmp_keys),
                'compute_all_27': agg(p30_tok, all_keys),
            },
            'lfm3_2048': {
                'compare': eval_compare_run('lfm3_2048', cmp_items, l2048_rows, plan, rule_pages, policy_pages, l2_tok),
                'compute_compare': agg(l2_tok, cmp_keys),
            },
            'lfm3_16k_4calls': {
                'compare': eval_compare_run('lfm3_16k_4calls', l16_items, l16_rows, plan, rule_pages, policy_pages, l16_tok),
                'compute_compare': agg(l16_tok, [x['input'] for x in l16_items]),
            },
            'groq_gpt_oss_120b': {
                'extraction': score_extraction(ext_items, groq_rows, plan, rule_pages, policy_pages),
                'compare': eval_compare_run('groq_gpt_oss_120b', cmp_items, groq_rows, plan, rule_pages, policy_pages, groq_tok),
                'compute_compare': agg(groq_tok, cmp_keys),
                'compute_all_27': agg(groq_tok, all_keys),
                'rate_limits': {
                    'retries_429': 5,
                    'first_headers': next((r.get('rate_limits') for r in groq_list if r.get('rate_limits')), None),
                    'last_headers': next((r.get('rate_limits') for r in reversed(groq_list) if r.get('rate_limits')), None),
                },
            },
            'gemini_3_1_flash_lite': {
                'extraction': score_extraction(ext_items, gem_rows, plan, rule_pages, policy_pages),
                'compare': eval_compare_run('gemini_3_1_flash_lite', cmp_items, gem_rows, plan, rule_pages, policy_pages, gem_tok),
                'compute_compare': agg(gem_tok, cmp_keys),
                'compute_all_27': agg(gem_tok, all_keys),
                'rate_limits': {'retries_429': 0},
            },
            'gemini_4_hydrogen_partial': {
                'completed_calls': len(hyd_list),
                'status': 'cancelled_due_to_latency_avg_84s_per_call',
                'extraction': score_extraction(ext_items, hyd_rows, plan, rule_pages, policy_pages) if hyd_rows else None,
                'latencies_s': [r.get('elapsed') for r in hyd_list],
                'reasoning_tokens': [r.get('reasoning_tokens') for r in hyd_list],
            },
        },
    }
    (HERE / 'results_all.json').write_text(json.dumps(out, indent=2), encoding='utf8')

    # Print concise comparison table
    for name in ('lfm3_1024', 'lfm3_2048', 'lfm3_16k_4calls', 'groq_gpt_oss_120b', 'gemini_3_1_flash_lite'):
        m = out['models'][name]
        c = m['compare']
        print(f"\n=== {name.upper()} ===")
        if 'extraction' in m:
            e = m['extraction']
            print(f"  EXT rule={e['rule']['accepted_items']}/{e['rule']['raw_items']} ({e['rule']['accept_rate']:.1%}) nonOblEmpty={e['rule']['non_obligation_clean_empty']}/3 xp={e['rule']['cross_page_accepted']}/{e['rule']['cross_page_raw']} | pol={e['policy']['accepted_items']}/{e['policy']['raw_items']} ({e['policy']['accept_rate']:.1%})")
            print(f"  EXT rej_buckets={e['rejection_buckets']} actor_only_ok_action={e['actor_failed_while_action_valid']}")
        print(f"  CMP calls={c['calls']} done={c['done_reasons']} n={c['total_findings']} status={c['proposed_status']}")
        print(f"  CMP rQ={c['rule_quote_valid']} ({c['rule_quote_valid_rate']:.1%}) pQ={c['policy_quote_valid']} ({c['policy_quote_valid_rate']:.1%}) swaps={c['role_swapped_findings']} ({c['role_swap_rate']:.1%}) naira={c['naira_currency_corruptions']} nonOblGap={c['non_obligation_false_gaps']}")
        print(f"  CMP compute={m['compute_compare']}")
        if name == 'gemini_3_1_flash_lite':
            for pc in c['per_call']:
                brief = [(i['status'], 'rQ=' + ('OK' if i['rule_quote_valid'] else 'XX'), 'pQ=' + ('OK' if i['policy_quote_valid'] else 'XX'), 'SWAP' if i['role_swapped'] else '', 'NGN' if i['has_naira'] else '') for i in pc['items']]
                print(f"    {pc['short']} p{pc['rule_page']:02d} {pc['category']:21s} -> {brief}")
                for it in pc['items']:
                    if pc['short'] in ('4e6f20a8', 'a4bd68ec', '2b48e607', '34cbebbc'):
                        print(f"       {it['status']:12s} r={it['rule_quote'][:75]!r} | p={it['policy_quote'][:75]!r} | drf={it['draft'][:90]!r}")

    print('\n=== GEMINI 4 HYDROGEN PARTIAL ===')
    print(json.dumps(out['models']['gemini_4_hydrogen_partial'], indent=2))


if __name__ == '__main__':
    main()
