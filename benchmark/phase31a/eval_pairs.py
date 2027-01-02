"""Phase 31A — Evaluate frozen v1_baseline vs v2_fixed across 3 diverse matched pairs."""
import argparse
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import re
import time

import httpx

ROOT = Path('F:/NewWorkspace/VoyagerAI-31a')
DATA = ROOT / 'data' / 'phase31a'
ENV_FILE = Path('F:/NewWorkspace/VoyagerAI-30b/data/phase30b/.env.hosted')
GEMINI_MODEL = 'gemini-3.1-flash-lite'
GEMINI_URL = f'https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent'
GROQ_MODEL = 'openai/gpt-oss-120b'
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'

PAIRS = [
    ('pair1', '0ed790586208.pdf', '6132acb3ef34.pdf'),
    ('pair2', '8ed427e18c04.pdf', '048d4ab70e8f.pdf'),
    ('pair3', '198461dac1f0.pdf', 'a237106721d1.pdf'),
]

RE_DUTY_MODAL = re.compile(r'\b(?:shall|must|required to|entitled to|prohibited|not permitted|not levy|shall not)\b', re.IGNORECASE)
RE_TOC_NOISE = re.compile(r'table of contents|\.{4,}', re.IGNORECASE)


def load_key(name):
    v = os.environ.get(name, '').strip()
    if v:
        return v
    for line in ENV_FILE.read_text(encoding='utf8').splitlines():
        if line.startswith(name + '='):
            return line.split('=', 1)[1].strip()
    raise RuntimeError(f'Missing {name}')


def load_pipeline_mod(path: Path):
    spec = importlib.util.spec_from_file_location('pipe_mod', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def select_generic_clauses(rule_rec, cap=8):
    """Zero doc-specific rules: pick evenly spaced substantive binding clauses."""
    cands = []
    for n in rule_rec['nodes']:
        if n['kind'] not in ('clause', 'paragraph'):
            continue
        t = n['text'].strip()
        if len(t) < 90:
            continue
        if RE_TOC_NOISE.search(t):
            continue
        if not RE_DUTY_MODAL.search(t):
            continue
        # Skip boilerplate legal recitals on page 1 ("in exercise of the powers conferred...")
        if n['pages'][0] == 1 and re.search(r'in exercise of the powers|short title and commencement', t, re.IGNORECASE):
            continue
        # Skip blank application form fill-ins
        if t.count('___') >= 3:
            continue
        cands.append(n)
    if len(cands) <= cap:
        return cands
    # Deterministic even spread across the entire regulation (start -> middle -> end)
    step = (len(cands) - 1) / (cap - 1)
    chosen = []
    seen = set()
    for i in range(cap):
        idx = round(i * step)
        if idx not in seen:
            seen.add(idx)
            chosen.append(cands[idx])
    return chosen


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
        resp = client.post(GEMINI_URL, json=body)
        el = round(time.perf_counter() - t0, 3)
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep((20 if resp.status_code == 429 else 5) * (attempt + 1))
            continue
        resp.raise_for_status()
        d = resp.json()
        ch = (d.get('candidates') or [{}])[0]
        parts = ch.get('content', {}).get('parts', [])
        raw = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        return parsed, ch.get('finishReason'), d.get('usageMetadata') or {}, el
    raise RuntimeError('Gemini retry exhausted')


def call_groq(client, system, user, schema, max_tokens=2048):
    body = {
        'model': GROQ_MODEL,
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
        'max_completion_tokens': max_tokens,
        'temperature': 0,
        'reasoning_effort': 'low',
        'response_format': {'type': 'json_schema', 'json_schema': {'name': 'phase31a', 'strict': True, 'schema': schema}},
    }
    for attempt in range(4):
        t0 = time.perf_counter()
        resp = client.post(GROQ_URL, json=body)
        el = round(time.perf_counter() - t0, 3)
        if resp.status_code == 429:
            wait_s = min(max(float(resp.headers.get('retry-after') or (20 * (attempt + 1))), 6.0), 75.0)
            time.sleep(wait_s)
            continue
        if resp.status_code == 400:
            return None, 'HTTP400', {}, el
        resp.raise_for_status()
        d = resp.json()
        ch = d['choices'][0]
        usage = d.get('usage') or {}
        try:
            parsed = json.loads(ch['message']['content'] or '')
        except ValueError:
            parsed = None
        return parsed, ch.get('finish_reason'), usage, el
    return None, '429_exhausted', {}, 0.0


def run_variant(variant, recon_dir, pipe_path, use_unified_prompts=False, run_groq_subset=False):
    pipe = load_pipeline_mod(pipe_path)
    out_file = DATA / f'eval_{variant}.json'

    # Unified prompts ONLY enabled for v2_fixed!
    if use_unified_prompts:
        compare_prompt = """You are a banking regulatory compliance analyst.
Compare EVERY distinct binding duty in the RULE section against the retrieved POLICY sections/tables.
Use ONLY the provided span IDs (R-S### for rule, P-S### for policy). Do NOT copy long quotes.
Use this EXACT verdict taxonomy:
- `gap`: Policy explicitly contradicts the rule OR imposes an incompatible limit, unit, trigger, condition, or omits a carve-out that contradicts a blanket policy statement.
- `aligned`: Policy clearly satisfies ALL key terms, units, thresholds, deadlines, and scope of that duty.
- `insufficient`: Absence of evidence — the rule duty is NOT addressed in the retrieved policy passages (either missing from the policy OR retrieval may not have found it). Do NOT mark `aligned` when absent, and do NOT mark `gap` unless a cited policy passage actually conflicts or makes an incompatible promise.
Rules:
- Always cite >=1 R-S### ID. Cite P-S### IDs for `gap` and `aligned`; empty P-S### array allowed for `insufficient`.
- For `gap` or `insufficient`, write a concise draft clause in `draft` preserving exact amounts, currency (₹), %, day counts, and calendar/working units from the rule. For `aligned`, leave `draft` empty.
- Never swap R-* and P-* IDs. Return empty findings array if there is no binding duty."""

        eval_prompt = """You are an independent adversarial compliance evaluator.
Evaluate the proposed finding strictly against the exact cited RULE spans and POLICY spans using the EXACT same verdict taxonomy as the reasoner:
- `gap`: Cited policy explicitly contradicts the rule OR states an incompatible limit/unit/trigger/condition.
- `aligned`: Cited policy clearly satisfies ALL key terms, units, thresholds, deadlines, and scope.
- `insufficient`: Absence of evidence — the duty is NOT addressed in the cited policy spans (policy_evidence is empty or unrelated). Do NOT reject `insufficient` merely because the rule is mandatory; `insufficient` is the CORRECT status when policy evidence is absent or does not conflict.
Check carefully:
1. Does the rule actually impose the stated duty?
2. Is the proposed status (`gap`, `aligned`, or `insufficient`) strictly consistent with the exact cited evidence? (Watch for `aligned` hiding stricter deadlines, units, provisos, or missing carve-outs!)
3. If `draft` is non-empty, does it preserve EVERY exact number, currency (₹), %, day count, and calendar/working unit WITHOUT contradicting itself or keeping outdated terms?
Output `supported`, `uncertain` (genuine nuance/missing context requiring human review), or `rejected` (clearly wrong verdict, unsupported claim, or material draft error)."""
    else:
        compare_prompt = pipe.COMPARE_PROMPT
        eval_prompt = pipe.EVAL_PROMPT

    # Check literal hardcoded target_labels from phase31p on each rule!
    hardcoded_labels = {'76C', '76D', '76E', '76G', '76H', '76I', '76J', '76K', '76L', '76M', '76N', '76O', '76Q', '76R', '76S', '76T', '76U', '76V'}
    hardcoded_hits = {}

    gem_key = load_key('GEMINI_API_KEY')
    groq_key = load_key('GROQ_API_KEY') if run_groq_subset else None

    all_pairs_out = {}
    groq_out = []

    with httpx.Client(headers={'x-goog-api-key': gem_key}, trust_env=False, timeout=90) as gc:
        grc = httpx.Client(headers={'Authorization': 'Bearer ' + groq_key}, trust_env=False, timeout=90) if groq_key else None
        try:
            for pid, rfile, pfile in PAIRS:
                r_rec = json.loads((recon_dir / f'R-{rfile[:8]}*' if False else sorted(recon_dir.glob('R-*.json'), key=lambda x: x.stat().st_mtime)[0]).read_text(encoding='utf8')) if False else None
                # Load exact cache file by sha256 prefix matching pdf filename -> compute sha
                import hashlib
                r_sha = hashlib.sha256((Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs') / rfile).read_bytes()).hexdigest()[:12]
                p_sha = hashlib.sha256((Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs') / pfile).read_bytes()).hexdigest()[:12]
                r_rec = json.loads((recon_dir / f'R-{r_sha}.json').read_text(encoding='utf8'))
                p_rec = json.loads((recon_dir / f'P-{p_sha}.json').read_text(encoding='utf8'))

                hc = sum(1 for n in r_rec['nodes'] if n.get('label') in hardcoded_labels)
                hardcoded_hits[pid] = hc

                pol_pool = [n for n in p_rec['nodes'] if n['kind'] in ('clause', 'table', 'paragraph') and len(n['text'].strip()) >= 30]
                bm25 = pipe.build_bm25(pol_pool)
                span_text = {sp['id']: sp['text'] for n in r_rec['nodes'] for sp in n['spans']}
                span_text.update({sp['id']: sp['text'] for n in p_rec['nodes'] for sp in n['spans']})

                targets = select_generic_clauses(r_rec, cap=8)
                print(f'[{variant}] {pid}: hardcoded_phase31p_hits={hc} generic_selected={len(targets)}', flush=True)

                pair_findings = []
                cmp_s = eval_s = 0.0
                in_tok = out_tok = rs_tok = 0
                cmp_calls = eval_calls = 0

                for ti, rn in enumerate(targets):
                    pack, top5 = pipe.rank_policy(rn, pol_pool, p_rec['edges'], bm25, top_k=4)
                    allowed_r = {sp['id'] for sp in rn['spans']}
                    allowed_p = {sp['id'] for p in pack for sp in p['spans']}

                    rule_block = f"RULE SECTION {rn['id']} (label={rn['label']}, pages={rn['pages']}):\n" + '\n'.join(
                        f"[{sp['id']}] {sp['text']}" for sp in rn['spans']
                    )
                    pol_blocks = [
                        f"POLICY SECTION {pn['id']} (label={pn['label']}, kind={pn['kind']}, pages={pn['pages']}):\n"
                        + '\n'.join(f"[{sp['id']}] {sp['text']}" for sp in pn['spans'])
                        for pn in pack
                    ]
                    user_prompt = rule_block + '\n\n' + '\n\n'.join(pol_blocks)

                    time.sleep(1.5)
                    obj, fin, usage, el = call_gemini(gc, compare_prompt, user_prompt, pipe.COMPARE_SCHEMA, max_tokens=2048)
                    cmp_calls += 1
                    cmp_s += el
                    in_tok += usage.get('promptTokenCount') or 0
                    out_tok += usage.get('candidatesTokenCount') or 0
                    rs_tok += usage.get('thoughtsTokenCount') or 0

                    # Groq small matched subset: first 2 targets per pair (6 total compare calls!)
                    if grc is not None and ti < 2:
                        time.sleep(6.0)
                        gobj, gfin, gusage, gel = call_groq(grc, compare_prompt, user_prompt, pipe.COMPARE_SCHEMA, max_tokens=2048)
                        g_fs = (gobj or {}).get('findings', [])
                        g_valid_r = sum(1 for gf in g_fs if all(x in allowed_r for x in gf['rule_span_ids']) and gf['rule_span_ids'])
                        g_valid_p = sum(1 for gf in g_fs if all(x in allowed_p for x in gf['policy_span_ids']))
                        g_det = sum(1 for gf in g_fs if pipe.deterministic_verify(gf, allowed_r, allowed_p, span_text))
                        groq_out.append({
                            'pair': pid, 'rule_node': rn['id'], 'rule_label': rn['label'],
                            'finish': gfin, 'elapsed': gel,
                            'in_tok': gusage.get('prompt_tokens'), 'out_tok': gusage.get('completion_tokens'),
                            'findings': len(g_fs),
                            'status_counts': dict(Counter(gf['status'] for gf in g_fs)),
                            'valid_r_ids': g_valid_r, 'valid_p_ids': g_valid_p, 'det_flagged': g_det,
                        })
                        print(f'  GROQ {pid}/{rn["id"]} fin={gfin} n={len(g_fs)} {gel}s', flush=True)

                    if not obj or 'findings' not in obj:
                        print(f'  GEM {pid}/{rn["id"]} INVALID_JSON fin={fin}', flush=True)
                        continue

                    for f in obj['findings']:
                        det_flags = pipe.deterministic_verify(f, allowed_r, allowed_p, span_text)
                        r_q = ' '.join(span_text[i] for i in f['rule_span_ids'] if i in span_text)
                        p_q = ' '.join(span_text[i] for i in f['policy_span_ids'] if i in span_text)

                        ev = {'verdict': 'rejected', 'challenge_reason': 'failed_det_id', 'draft_accurate': False}
                        if not any(fl.startswith(('cross_doc', 'unknown', 'no_rule')) for fl in det_flags):
                            ev_user = (
                                f"PROPOSED STATUS: {f['status']}\n"
                                f"RULE EVIDENCE:\n{r_q}\n\n"
                                f"POLICY EVIDENCE:\n{p_q or '(none cited)'}\n\n"
                                f"REASON: {f['reason']}\n"
                                f"DRAFT: {f['draft'] or '(none)'}"
                            )
                            time.sleep(1.0)
                            ev, ev_fin, ev_usage, ev_el = call_gemini(gc, eval_prompt, ev_user, pipe.EVAL_SCHEMA, max_tokens=1024)
                            if not ev or 'verdict' not in ev:
                                ev = {'verdict': 'uncertain', 'challenge_reason': f'eval_parse({ev_fin})', 'draft_accurate': False}
                            eval_calls += 1
                            eval_s += ev_el
                            in_tok += ev_usage.get('promptTokenCount') or 0
                            out_tok += ev_usage.get('candidatesTokenCount') or 0
                            rs_tok += ev_usage.get('thoughtsTokenCount') or 0

                        pair_findings.append({
                            'rule_node_id': rn['id'],
                            'rule_label': rn['label'],
                            'rule_pages': rn['pages'],
                            'proposed_status': f['status'],
                            'rule_span_ids': f['rule_span_ids'],
                            'policy_span_ids': f['policy_span_ids'],
                            'rule_quote_sliced': r_q[:300],
                            'policy_quote_sliced': p_q[:300],
                            'reason': f['reason'][:280],
                            'draft': f['draft'][:280],
                            'det_flags': det_flags,
                            'evaluator': ev,
                        })

                props = Counter(x['proposed_status'] for x in pair_findings)
                evs = Counter(x['evaluator']['verdict'] for x in pair_findings)
                det_c = Counter(fl for x in pair_findings for fl in x['det_flags'])
                id_r_ok = sum(1 for x in pair_findings if not any('rule_id' in fl for fl in x['det_flags']))
                id_p_ok = sum(1 for x in pair_findings if not any('policy_id' in fl for fl in x['det_flags']))
                all_pairs_out[pid] = {
                    'rule_file': rfile, 'policy_file': pfile,
                    'hardcoded_phase31p_hits': hc,
                    'generic_clauses_tested': len(targets),
                    'compare_calls': cmp_calls, 'evaluator_calls': eval_calls,
                    'total_findings': len(pair_findings),
                    'proposed_status': dict(props),
                    'evaluator_verdicts': dict(evs),
                    'det_flags': dict(det_c),
                    'valid_rule_ids': f'{id_r_ok}/{len(pair_findings)}',
                    'valid_policy_ids': f'{id_p_ok}/{len(pair_findings)}',
                    'compute': {'cmp_s': round(cmp_s, 2), 'eval_s': round(eval_s, 2), 'in_tok': in_tok, 'out_tok': out_tok, 'rs_tok': rs_tok},
                    'findings': pair_findings,
                }
                print(f'  DONE {pid}: n={len(pair_findings)} prop={dict(props)} ev={dict(evs)} det={dict(det_c)} ids={id_r_ok}/{id_p_ok} t={cmp_s+eval_s:.1f}s', flush=True)
        finally:
            if grc is not None:
                grc.close()

    payload = {
        'variant': variant,
        'gemini_model': GEMINI_MODEL,
        'groq_model': GROQ_MODEL if run_groq_subset else None,
        'hardcoded_phase31p_hits': hardcoded_hits,
        'pairs': all_pairs_out,
        'groq_subset': groq_out,
    }
    out_file.write_text(json.dumps(payload, indent=2), encoding='utf8')
    print(f'SAVED {out_file}', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('variant', choices=('v1_baseline', 'v2_fixed'))
    ap.add_argument('--groq', action='store_true')
    args = ap.parse_args()
    recon_dir = DATA / ('recon_baseline' if args.variant == 'v1_baseline' else 'recon_fixed')
    run_variant(args.variant, recon_dir, ROOT / 'benchmark' / 'phase31p' / 'pipeline.py', use_unified_prompts=(args.variant == 'v2_fixed'), run_groq_subset=args.groq)
