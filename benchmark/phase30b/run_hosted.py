"""Run the locked 27-job Phase 30B matched subset on Groq GPT-OSS 120B and Gemini."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import httpx

from benchmark.phase26groq.run import RATE_HEADERS, ENDPOINT as GROQ_ENDPOINT
from benchmark.phase26w.oss import MODEL as GROQ_MODEL
from benchmark.phase28 import engine

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
OUT = ROOT / 'data' / 'phase30b'
ENV_FILE = OUT / '.env.hosted'
EXPECTED_SUBSET_SHA = '0cdb794a6908e957c50ccc843fbe95830e174c82e3d0744c6c5186333b0c5c44'


def load_key(name):
    val = os.environ.get(name, '').strip()
    if val:
        return val
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding='utf8').splitlines():
            if line.strip().startswith(name + '='):
                return line.split('=', 1)[1].strip()
    raise RuntimeError(f'Missing {name}')


def load_subset():
    raw = (HERE / 'subset.json').read_bytes()
    if sha256(raw).hexdigest() != EXPECTED_SUBSET_SHA:
        raise ValueError('subset.json hash drift')
    subset = json.loads(raw.decode('utf8'))
    batch_rows = [json.loads(l) for l in (P30_DATA / 'batch.jsonl').read_bytes().splitlines()]
    by_input = {r['meta']['input']: r for r in batch_rows}
    ordered = []
    for item in subset['items']:
        r = by_input[item['input']]
        ordered.append((item, r['meta'], r['params'], r['schema']))
    return ordered


def run_groq(max_tokens=4096):
    key = load_key('GROQ_API_KEY')
    items = load_subset()
    out_file = OUT / '30b-groq-gpt-oss-120b.jsonl'
    if out_file.exists():
        raise FileExistsError(out_file)
    print(f'GROQ_START model={GROQ_MODEL} calls={len(items)} max_completion_tokens={max_tokens}', flush=True)
    with httpx.Client(headers={'Authorization': 'Bearer ' + key}, trust_env=False, timeout=120) as client, out_file.open('w', encoding='utf8') as out:
        for idx, (sub, meta, params, schema) in enumerate(items):
            if idx:
                time.sleep(6)
            body = dict(
                params,
                model=GROQ_MODEL,
                max_completion_tokens=max_tokens,
                reasoning_effort='low',
                response_format=dict(
                    type='json_schema',
                    json_schema=dict(name='phase30b', strict=True, schema=schema),
                ),
            )
            row = None
            for attempt in range(4):
                t0 = time.perf_counter()
                try:
                    resp = client.post(GROQ_ENDPOINT, json=body)
                    elapsed = round(time.perf_counter() - t0, 4)
                    rl = {h: resp.headers[h] for h in RATE_HEADERS if h in resp.headers}
                    row = dict(meta, category=sub['category'], model=GROQ_MODEL, status=resp.status_code, elapsed=elapsed, rate_limits=rl)
                    if resp.status_code == 429:
                        wait_s = float(rl.get('retry-after') or (25 * (attempt + 1)))
                        wait_s = min(max(wait_s, 5.0), 90.0)
                        print(f'  [{idx+1}/{len(items)}] {sub["short"]} 429 waiting {wait_s:.1f}s (attempt {attempt+1})', flush=True)
                        time.sleep(wait_s)
                        continue
                    if resp.status_code == 400:
                        err = resp.json().get('error', {}) if resp.headers.get('content-type', '').startswith('application/json') else {}
                        row['provider_code'] = err.get('code')
                        row['provider_type'] = err.get('type')
                        row['error'] = 'HTTP400'
                        break
                    resp.raise_for_status()
                    data = resp.json()
                    ch = data['choices'][0]
                    usage = data.get('usage', {})
                    row.update(
                        done_reason=ch.get('finish_reason'),
                        raw=ch['message']['content'] or '',
                        prompt_tokens=usage.get('prompt_tokens'),
                        completion_tokens=usage.get('completion_tokens'),
                        reasoning_tokens=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens'),
                    )
                    break
                except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
                    row = dict(meta, category=sub['category'], model=GROQ_MODEL, error=type(exc).__name__, elapsed=round(time.perf_counter() - t0, 4))
                    if attempt < 3:
                        time.sleep(10 * (attempt + 1))
                    else:
                        break
            out.write(json.dumps(row) + '\n')
            out.flush()
            print(f'  [{idx+1}/{len(items)}] {sub["short"]} {meta["stage"]:7s} status={row.get("status")} dr={row.get("done_reason")} in={row.get("prompt_tokens")} out={row.get("completion_tokens")} rs={row.get("reasoning_tokens")} {row.get("elapsed")}s', flush=True)
            if row.get('status') in (401, 403):
                raise RuntimeError('Groq auth failed')
    print('GROQ_DONE', flush=True)


def run_gemini(model, max_tokens=4096, sleep_s=13.0):
    key = load_key('GEMINI_API_KEY')
    items = load_subset()
    slug = model.replace('/', '-')
    out_file = OUT / f'30b-gemini-{slug}.jsonl'
    if out_file.exists():
        raise FileExistsError(out_file)
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    print(f'GEMINI_START model={model} calls={len(items)} maxOutputTokens={max_tokens} sleep={sleep_s}s', flush=True)
    with httpx.Client(headers={'x-goog-api-key': key}, trust_env=False, timeout=120) as client, out_file.open('w', encoding='utf8') as out:
        for idx, (sub, meta, params, schema) in enumerate(items):
            if idx:
                time.sleep(sleep_s)
            system, user = params['messages']
            cfg = dict(
                maxOutputTokens=max_tokens,
                temperature=0,
                responseMimeType='application/json',
                responseJsonSchema=schema,
            )
            if '2.5' in model or '3' in model or '4' in model:
                cfg['thinkingConfig'] = dict(thinkingBudget=0) if '2.5-flash' in model else dict(thinkingLevel='low')
            body = dict(
                systemInstruction=dict(parts=[dict(text=system['content'])]),
                contents=[dict(role='user', parts=[dict(text=user['content'])])],
                generationConfig=cfg,
            )
            row = None
            for attempt in range(4):
                t0 = time.perf_counter()
                try:
                    resp = client.post(url, json=body)
                    elapsed = round(time.perf_counter() - t0, 4)
                    row = dict(meta, category=sub['category'], model=model, status=resp.status_code, elapsed=elapsed)
                    if resp.status_code == 429:
                        wait_s = min(max(float(resp.headers.get('retry-after') or (30 * (attempt + 1))), 10.0), 90.0)
                        print(f'  [{idx+1}/{len(items)}] {sub["short"]} 429 waiting {wait_s:.1f}s (attempt {attempt+1})', flush=True)
                        time.sleep(wait_s)
                        continue
                    data = resp.json()
                    if resp.status_code != 200:
                        err = data.get('error', {}) if isinstance(data, dict) else {}
                        row['error'] = err.get('status') or f'HTTP{resp.status_code}'
                        row['error_message'] = str(err.get('message', ''))[:160]
                        break
                    choice = (data.get('candidates') or [{}])[0]
                    finish = choice.get('finishReason', 'unknown')
                    parts = choice.get('content', {}).get('parts', [])
                    usage = data.get('usageMetadata') or {}
                    row.update(
                        raw=''.join(p.get('text', '') for p in parts if not p.get('thought')),
                        done_reason='stop' if finish == 'STOP' else ('length' if finish == 'MAX_TOKENS' else finish),
                        version=data.get('modelVersion'),
                        prompt_tokens=usage.get('promptTokenCount'),
                        completion_tokens=usage.get('candidatesTokenCount'),
                        reasoning_tokens=usage.get('thoughtsTokenCount'),
                    )
                    break
                except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
                    row = dict(meta, category=sub['category'], model=model, error=type(exc).__name__, elapsed=round(time.perf_counter() - t0, 4))
                    if attempt < 3:
                        time.sleep(10 * (attempt + 1))
                    else:
                        break
            out.write(json.dumps(row) + '\n')
            out.flush()
            print(f'  [{idx+1}/{len(items)}] {sub["short"]} {meta["stage"]:7s} status={row.get("status")} dr={row.get("done_reason")} in={row.get("prompt_tokens")} out={row.get("completion_tokens")} rs={row.get("reasoning_tokens")} {row.get("elapsed")}s', flush=True)
            if row.get('status') in (401, 403):
                raise RuntimeError('Gemini auth failed')
            if row.get('status') == 429:
                print('GEMINI_QUOTA_EXHAUSTED_STOPPING', flush=True)
                break
    print('GEMINI_DONE', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('provider', choices=('groq', 'gemini'))
    ap.add_argument('--model', default='gemini-2.5-flash')
    ap.add_argument('--max-tokens', type=int, default=4096)
    ap.add_argument('--sleep', type=float, default=13.0)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.provider == 'groq':
        run_groq(args.max_tokens)
    else:
        run_gemini(args.model, args.max_tokens, args.sleep)
