"""Phase 31 Prototype — Layers 3, 4, 5 & 6: Impact discovery, span-ID reasoning, verifier & evaluator."""
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import time

import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / 'data' / 'phase31p'
ENV_FILE = Path('F:/NewWorkspace/VoyagerAI-30b/data/phase30b/.env.hosted')
LABELS_FILE = Path('F:/NewWorkspace/VoyagerAI-30/benchmark/phase30/labels.json')
MODEL = 'gemini-3.1-flash-lite'
URL = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'

STOP = {
    'the', 'and', 'for', 'with', 'that', 'this', 'from', 'shall', 'will', 'are', 'not',
    'any', 'all', 'its', 'her', 'his', 'she', 'has', 'have', 'been', 'also', 'such',
    'per', 'case', 'cases', 'under', 'into', 'upon', 'where', 'which', 'may', 'but',
    'bank', 'banks', 'customer', 'customers', 'ebt', 'ebts', 'transaction', 'transactions',
}

COMPARE_SCHEMA = {
    'type': 'object',
    'properties': {
        'findings': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'rule_span_ids': {'type': 'array', 'items': {'type': 'string'}},
                    'policy_span_ids': {'type': 'array', 'items': {'type': 'string'}},
                    'status': {'type': 'string', 'enum': ['gap', 'aligned', 'insufficient']},
                    'reason': {'type': 'string'},
                    'draft': {'type': 'string'},
                },
                'required': ['rule_span_ids', 'policy_span_ids', 'status', 'reason', 'draft'],
                'additionalProperties': False,
            },
        }
    },
    'required': ['findings'],
    'additionalProperties': False,
}

EVAL_SCHEMA = {
    'type': 'object',
    'properties': {
        'verdict': {'type': 'string', 'enum': ['supported', 'uncertain', 'rejected']},
        'challenge_reason': {'type': 'string'},
        'draft_accurate': {'type': 'boolean'},
    },
    'required': ['verdict', 'challenge_reason', 'draft_accurate'],
    'additionalProperties': False,
}

COMPARE_PROMPT = """You are a banking regulatory compliance analyst.
Compare EVERY distinct binding duty in the RULE section against the retrieved POLICY sections/tables.
Use ONLY the provided span IDs (R-S### for rule, P-S### for policy). Do NOT copy long quotes.
Rules:
- Use `gap` when the policy makes an explicitly incompatible promise (e.g., wrong day count, wrong unit calendar vs working, wrong %, missing carve-out that contradicts a blanket rule).
- Use `aligned` only when the policy satisfies ALL key terms, units, thresholds, and deadlines of that duty.
- Use `insufficient` when the duty is absent or only vaguely referenced in the policy.
- Always cite at least one R-S### ID in `rule_span_ids`. Cite relevant P-S### IDs in `policy_span_ids` (empty array allowed for `insufficient` if truly absent).
- For `gap` or `insufficient`, write a concise, faithful replacement/addition clause in `draft` preserving exact amounts, currencies (₹), percentages, day counts, and calendar/working units from the rule. For `aligned`, leave `draft` empty.
- Never swap R-* and P-* IDs. If the rule section contains no binding duty, return an empty array."""

EVAL_PROMPT = """You are an independent adversarial compliance evaluator.
Challenge the proposed finding strictly against the exact cited RULE spans and POLICY spans.
Check:
1. Does the rule actually impose the stated duty (actor, scope, trigger, exception)?
2. Does the cited policy actually support the proposed status (`gap`, `aligned`, or `insufficient`)?
   - Watch carefully for `aligned` when the rule has a stricter deadline (e.g., 5 calendar days vs 8 working days), unit, or threshold!
3. If `draft` is non-empty, does it preserve EVERY exact number, currency symbol (₹), percentage, day count, and calendar/working distinction WITHOUT contradicting itself or keeping outdated policy terms (e.g., keeping "90 days")?
Output:
- `supported` if verdict, citations, and draft (when present) are clearly accurate.
- `uncertain` if nuance/exception/missing context requires human legal review.
- `rejected` if verdict is clearly wrong, unsupported, or draft contains a material numeric/currency/unit error."""


def load_key():
    v = os.environ.get('GEMINI_API_KEY', '').strip()
    if v:
        return v
    for line in ENV_FILE.read_text(encoding='utf8').splitlines():
        if line.startswith('GEMINI_API_KEY='):
            return line.split('=', 1)[1].strip()
    raise RuntimeError('Missing GEMINI_API_KEY')


def tok(s):
    return [t for t in re.findall(r'[a-z0-9₹%]{2,}', s.casefold()) if t not in STOP]


def build_bm25(policy_nodes):
    docs = [tok((n.get('title') or '') + ' ' + n['text']) for n in policy_nodes]
    N = max(1, len(docs))
    avgdl = sum(len(d) for d in docs) / N
    df = Counter()
    for d in docs:
        for t in set(d):
            df[t] += 1
    idf = {t: math.log(1 + (N - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    return docs, avgdl, idf


def rank_policy(rule_node, policy_nodes, policy_edges, bm25, top_k=4):
    docs, avgdl, idf = bm25
    q = tok((rule_node.get('title') or '') + ' ' + rule_node['text'])
    q_counts = Counter(q)
    scores = []
    for i, n in enumerate(policy_nodes):
        tf = Counter(docs[i])
        dl = max(1, len(docs[i]))
        sc = 0.0
        for t, qf in q_counts.items():
            if t not in tf:
                continue
            f = tf[t]
            sc += idf.get(t, 0.0) * (f * 2.5) / (f + 1.5 * (0.25 + 0.75 * dl / max(1.0, avgdl))) * min(2.0, 1 + 0.2 * qf)
        # Boost substantive clauses/tables over thin headers
        if n['kind'] in ('clause', 'table'):
            sc *= 1.15
        scores.append((sc, n['id']))
    scores.sort(key=lambda x: -x[0])
    chosen = [nid for sc, nid in scores[:top_k] if sc > 0]
    # 1-hop REFERENCES expansion (pulls Table 1 & Table 2 when Scenario 3 is hit!).
    node_by_id = {n['id']: n for n in policy_nodes}
    expanded = list(chosen)
    for nid in list(chosen):
        for e in policy_edges:
            if e['type'] == 'REFERENCES' and e['from'] == nid:
                tgt = e['to']
                if tgt in node_by_id and node_by_id[tgt]['kind'] == 'table' and tgt not in expanded:
                    expanded.append(tgt)
    return [node_by_id[nid] for nid in expanded[:6]], [(round(sc, 3), nid) for sc, nid in scores[:5]]


def extract_money_and_days(text):
    t = text.replace(',', '').replace('\u202f', ' ').casefold()
    money = set(re.findall(r'(?:₹|rs\.?|inr|₦)\s*(\d+(?:\.\d+)?)', t))
    days = set(re.findall(r'\b(\d+)\s*(?:calendar|working)?\s*days?\b', t))
    word_map = {'three': '3', 'four': '4', 'five': '5', 'seven': '7', 'eight': '8', 'thirty': '30', 'forty-five': '45', 'sixty': '60', 'ninety': '90'}
    for w, d in word_map.items():
        if re.search(rf'\b{w}\s*(?:calendar|working)?\s*days?\b', t):
            days.add(d)
    bad_curr = bool(re.search(r'[₦$£€]', text))
    return money, days, bad_curr


def deterministic_verify(finding, allowed_r, allowed_p, span_text):
    flags = []
    r_ids = finding['rule_span_ids']
    p_ids = finding['policy_span_ids']
    if not r_ids:
        flags.append('no_rule_span_id')
    for rid in r_ids:
        if not rid.startswith('R-'):
            flags.append(f'cross_doc_rule_id:{rid}')
        elif rid not in allowed_r:
            flags.append(f'unknown_rule_id:{rid}')
    for pid in p_ids:
        if not pid.startswith('P-'):
            flags.append(f'cross_doc_policy_id:{pid}')
        elif pid not in allowed_p:
            flags.append(f'unknown_policy_id:{pid}')
    if finding['status'] != 'insufficient' and not p_ids:
        flags.append('missing_policy_span_id_for_verdict')

    draft = (finding.get('draft') or '').strip()
    if finding['status'] == 'gap' and not draft:
        flags.append('missing_draft')
    if draft and not flags:
        r_txt = ' '.join(span_text[rid] for rid in r_ids)
        r_money, r_days, _ = extract_money_and_days(r_txt)
        d_money, d_days, d_bad_curr = extract_money_and_days(draft)
        if d_bad_curr:
            flags.append('foreign_currency_symbol_in_draft')
        # Catch invented/inflated currency amounts (like Groq's ₹250,000 vs ₹25,000!).
        extra_money = d_money - r_money
        if extra_money:
            flags.append(f'draft_money_mismatch:{sorted(extra_money)}_not_in_rule{sorted(r_money)}')
        # Catch stale policy day numbers leaking into draft when NOT in rule (like LFM3 keeping "90 days"!).
        extra_days = d_days - r_days
        if extra_days:
            flags.append(f'draft_day_mismatch:{sorted(extra_days)}_not_in_rule{sorted(r_days)}')
    return flags


def call_gemini(client, system, user, schema, max_tokens=2048):
    body = {
        'systemInstruction': {'parts': [{'text': system}]},
        'contents': [{'role': 'user', 'parts': [{'text': user}]}],
        'generationConfig': {
            'maxOutputTokens': max_tokens,
            'temperature': 0,
            'responseMimeType': 'application/json',
            'responseJsonSchema': schema,
            'thinkingConfig': {'thinkingLevel': 'low'},
        },
    }
    for attempt in range(5):
        t0 = time.perf_counter()
        resp = client.post(URL, json=body)
        elapsed = round(time.perf_counter() - t0, 3)
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep((20 if resp.status_code == 429 else 5) * (attempt + 1))
            continue
        resp.raise_for_status()
        data = resp.json()
        ch = (data.get('candidates') or [{}])[0]
        parts = ch.get('content', {}).get('parts', [])
        raw = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
        usage = data.get('usageMetadata') or {}
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        return parsed, ch.get('finishReason'), usage, elapsed
    raise RuntimeError('Gemini 429 exhausted')


def main():
    rule = json.loads((DATA / 'rule.json').read_text(encoding='utf8'))
    policy = json.loads((DATA / 'policy.json').read_text(encoding='utf8'))

    # Substantive policy search pool (exclude tiny headings/captions)
    pol_pool = [n for n in policy['nodes'] if n['kind'] in ('clause', 'table', 'paragraph') and len(n['text'].strip()) >= 30]
    bm25 = build_bm25(pol_pool)

    # Layer 3: select substantive RBI DA/paragraph-85 duty nodes (generic: skip forms/illustrations/headers!)
    target_labels = {
        '76C', '76D', '76E', '76G', '76H', '76I', '76J', '76K', '76L', '76M',
        '76N', '76O', '76Q', '76R', '76S', '76T', '76U', '76V',
    }
    rule_targets = [
        n for n in rule['nodes']
        if n['label'] in target_labels or n['id'] == 'R-N036'
        or ('shall not levy any charges' in n['text'].casefold() and n['kind'] in ('clause', 'paragraph'))
    ]
    print(f'LAYER3_TARGETS={len(rule_targets)}', [(n['id'], n['label'], n['pages']) for n in rule_targets], flush=True)

    # Compute Layer 3 impact ranking + check Table-2 recall for 76M!
    impact = {}
    span_text = {}
    for n in rule['nodes']:
        for sp in n['spans']:
            span_text[sp['id']] = sp['text']
    for n in policy['nodes']:
        for sp in n['spans']:
            span_text[sp['id']] = sp['text']

    for rn in rule_targets:
        pack, top5 = rank_policy(rn, pol_pool, policy['edges'], bm25, top_k=4)
        impact[rn['id']] = {
            'rule_label': rn['label'],
            'rule_pages': rn['pages'],
            'policy_pack_ids': [p['id'] for p in pack],
            'policy_pack_labels': [f"{p['id']}:{p['label']}(p{p['pages'][0]})" for p in pack],
            'top5_bm25': top5,
        }
    (DATA / 'layer3_impact.json').write_text(json.dumps(impact, indent=2), encoding='utf8')
    # Check 76M pulled Table 2!
    for rn in rule_targets:
        if rn['label'] in ('76M', '76Q', '76R', '76T'):
            print(f"  L3 {rn['id']} {rn['label']} p{rn['pages']} -> {impact[rn['id']]['policy_pack_labels']}", flush=True)

    # Layers 4 & 5: span-ID compare + deterministic verify + independent 1-pass evaluator
    key = load_key()
    all_findings = []
    tot_cmp_s = tot_eval_s = 0.0
    tot_in = tot_out = tot_rs = 0
    cmp_calls = eval_calls = 0

    with httpx.Client(headers={'x-goog-api-key': key}, trust_env=False, timeout=90) as client:
        for rn in rule_targets:
            pack_ids = set(impact[rn['id']]['policy_pack_ids'])
            pack = [n for n in pol_pool if n['id'] in pack_ids]
            allowed_r = {sp['id'] for sp in rn['spans']}
            allowed_p = {sp['id'] for p in pack for sp in p['spans']}

            rule_block = f"RULE SECTION {rn['id']} (label={rn['label']}, pages={rn['pages']}):\n" + '\n'.join(
                f"[{sp['id']}] {sp['text']}" for sp in rn['spans']
            )
            pol_blocks = []
            for pn in pack:
                pol_blocks.append(
                    f"POLICY SECTION {pn['id']} (label={pn['label']}, kind={pn['kind']}, pages={pn['pages']}):\n"
                    + '\n'.join(f"[{sp['id']}] {sp['text']}" for sp in pn['spans'])
                )
            user_prompt = rule_block + '\n\n' + '\n\n'.join(pol_blocks)

            time.sleep(1.5)
            obj, fin, usage, el = call_gemini(client, COMPARE_PROMPT, user_prompt, COMPARE_SCHEMA, max_tokens=2048)
            cmp_calls += 1
            tot_cmp_s += el
            tot_in += usage.get('promptTokenCount') or 0
            tot_out += usage.get('candidatesTokenCount') or 0
            tot_rs += usage.get('thoughtsTokenCount') or 0
            if not obj or 'findings' not in obj:
                print(f"L4 {rn['id']} ({rn['label']}) fin={fin} INVALID_JSON {el}s", flush=True)
                continue
            print(f"L4 {rn['id']} ({rn['label']}) fin={fin} n={len(obj['findings'])} {el}s", flush=True)

            for f in obj['findings']:
                det_flags = deterministic_verify(f, allowed_r, allowed_p, span_text)
                r_quote = ' '.join(span_text[i] for i in f['rule_span_ids'] if i in span_text)
                p_quote = ' '.join(span_text[i] for i in f['policy_span_ids'] if i in span_text)

                # Layer 5 independent evaluator pass (runs on every non-structurally-broken finding!)
                ev = {'verdict': 'rejected', 'challenge_reason': 'failed_deterministic_id_check', 'draft_accurate': False}
                if not any(fl.startswith(('cross_doc', 'unknown', 'no_rule')) for fl in det_flags):
                    ev_user = (
                        f"PROPOSED STATUS: {f['status']}\n"
                        f"RULE EVIDENCE:\n{r_quote}\n\n"
                        f"POLICY EVIDENCE:\n{p_quote or '(none cited)'}\n\n"
                        f"REASON: {f['reason']}\n"
                        f"DRAFT: {f['draft'] or '(none)'}"
                    )
                    time.sleep(1.2)
                    ev, ev_fin, ev_usage, ev_el = call_gemini(client, EVAL_PROMPT, ev_user, EVAL_SCHEMA, max_tokens=1024)
                    if not ev or 'verdict' not in ev:
                        ev = {'verdict': 'uncertain', 'challenge_reason': f'evaluator_parse_error({ev_fin})', 'draft_accurate': False}
                    eval_calls += 1
                    tot_eval_s += ev_el
                    tot_in += ev_usage.get('promptTokenCount') or 0
                    tot_out += ev_usage.get('candidatesTokenCount') or 0
                    tot_rs += ev_usage.get('thoughtsTokenCount') or 0

                if det_flags:
                    final = 'human_review' if not any(x.startswith(('cross_doc', 'unknown')) for x in det_flags) else 'rejected'
                elif ev['verdict'] == 'supported' and (f['status'] == 'aligned' or ev['draft_accurate']):
                    final = 'verified'
                elif ev['verdict'] == 'rejected':
                    final = 'rejected'
                else:
                    final = 'human_review'

                all_findings.append({
                    'rule_node_id': rn['id'],
                    'rule_label': rn['label'],
                    'rule_pages': rn['pages'],
                    'proposed_status': f['status'],
                    'final_disposition': final,
                    'rule_span_ids': f['rule_span_ids'],
                    'policy_span_ids': f['policy_span_ids'],
                    'rule_quote_sliced': r_quote,
                    'policy_quote_sliced': p_quote,
                    'reason': f['reason'],
                    'draft': f['draft'],
                    'det_flags': det_flags,
                    'evaluator': ev,
                })

    # Layer 6: render clean human-reviewable redline Markdown preview!
    red_lines = ['# Phase 31 Prototype — Proposed Policy Redline Preview\n']
    for disp, heading in (('verified', 'Verified Changes (Evaluator + Deterministic Passed)'), ('human_review', 'Held for Human Review (Uncertain / Flagged)')):
        group = [x for x in all_findings if x['final_disposition'] == disp and x['proposed_status'] != 'aligned']
        red_lines.append(f'\n## {heading} ({len(group)})\n')
        for x in group:
            red_lines.append(f"### [{x['rule_node_id']}] {x['rule_label']} (p.{x['rule_pages']}) — `{x['proposed_status']}`")
            red_lines.append(f"- **Rule spans:** `{', '.join(x['rule_span_ids'])}`")
            red_lines.append(f"- **Policy spans:** `{', '.join(x['policy_span_ids']) or 'none'}`")
            red_lines.append(f"- **Reason:** {x['reason']}")
            red_lines.append(f"- **Proposed text:** {x['draft']}")
            red_lines.append(f"- **Evaluator:** `{x['evaluator']['verdict']}` — {x['evaluator']['challenge_reason']}")
            if x['det_flags']:
                red_lines.append(f"- **Deterministic flags:** `{', '.join(x['det_flags'])}`")
            red_lines.append('')
    (DATA / 'redline.md').write_text('\n'.join(red_lines), encoding='utf8')

    # Save structured output + compute headline stats.
    disp_counts = Counter(x['final_disposition'] for x in all_findings)
    prop_counts = Counter(x['proposed_status'] for x in all_findings)
    ev_counts = Counter(x['evaluator']['verdict'] for x in all_findings)
    det_flag_counts = Counter(fl for x in all_findings for fl in x['det_flags'])
    id_valid_r = sum(1 for x in all_findings if not any('rule_id' in fl for fl in x['det_flags']))
    id_valid_p = sum(1 for x in all_findings if not any('policy_id' in fl for fl in x['det_flags']))

    out = {
        'model': MODEL,
        'compare_calls': cmp_calls,
        'evaluator_calls': eval_calls,
        'total_findings': len(all_findings),
        'proposed_status': dict(prop_counts),
        'final_disposition': dict(disp_counts),
        'evaluator_verdicts': dict(ev_counts),
        'det_flag_counts': dict(det_flag_counts),
        'rule_span_id_valid': f'{id_valid_r}/{len(all_findings)}',
        'policy_span_id_valid': f'{id_valid_p}/{len(all_findings)}',
        'compute': {
            'compare_seconds': round(tot_cmp_s, 2),
            'evaluator_seconds': round(tot_eval_s, 2),
            'total_api_seconds': round(tot_cmp_s + tot_eval_s, 2),
            'total_in_tokens': tot_in,
            'total_out_tokens': tot_out,
            'total_reasoning_tokens': tot_rs,
        },
        'findings': all_findings,
    }
    (DATA / 'phase31p_run.json').write_text(json.dumps(out, indent=2), encoding='utf8')
    print('\n=== PHASE 31 PROTOTYPE SUMMARY ===')
    print(json.dumps({k: v for k, v in out.items() if k != 'findings'}, indent=2))


if __name__ == '__main__':
    main()
