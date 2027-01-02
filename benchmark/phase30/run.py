"""Run the unchanged Phase 28 pipeline on the locked Phase 30 real-world pair."""
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from benchmark.phase26l import local
from benchmark.phase28 import engine
from benchmark.phase28.release import guarded

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
OUT = ROOT / 'data' / 'phase30'
RULE_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
POLICY_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')
EXPECTED_LABELS_SHA = 'c14e97e275a2e502a4f119fbae82b97738667ac3c04831e47ae5ed8bb2775501'
EXPECTED_RULE_SHA = '3bad502ca7045e04fa0a875704f2a10680f1572b05954041da972dd6519e6b22'
EXPECTED_POLICY_SHA = '545dc9d60fe162fbdf9781e8dc1fa61ae44e48b379bd4c068c7046e4c8b714a4'


def main():
    labels_raw = (HERE / 'labels.json').read_bytes()
    if sha256(labels_raw).hexdigest() != EXPECTED_LABELS_SHA:
        raise ValueError('labels.json hash drift')
    rule_bytes = RULE_PDF.read_bytes()
    policy_bytes = POLICY_PDF.read_bytes()
    if sha256(rule_bytes).hexdigest() != EXPECTED_RULE_SHA:
        raise ValueError('rule PDF hash drift')
    if sha256(policy_bytes).hexdigest() != EXPECTED_POLICY_SHA:
        raise ValueError('policy PDF hash drift')

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    pair = engine.plan(rule_bytes, policy_bytes)
    t_plan = time.monotonic() - t0
    batch = list(engine.jobs(pair))

    # Preserve exact request batch for identical-input hosted model comparisons.
    batch_file = OUT / 'batch.jsonl'
    if not batch_file.exists():
        with batch_file.open('w', encoding='utf8') as f:
            for meta, params in batch:
                f.write(json.dumps(dict(meta=meta, params=params, schema=engine.schema(meta))) + '\n')

    # Save plan metadata (window boundaries, shortlist pages, skipped multi-page windows).
    docs, queries = pair
    plan_meta = {
        'rule_sha256': docs[0][0],
        'policy_sha256': docs[1][0],
        'plan_seconds': round(t_plan, 3),
        'total_jobs': len(batch),
        'by_stage': {s: sum(1 for m, _ in batch if m['stage'] == s) for s in ('rule', 'policy', 'compare')},
        'rule_pages': [len(p) for p in docs[0][1]],
        'policy_pages': [len(p) for p in docs[1][1]],
        'rule_windows': {k: [dict(p) for p in w] for k, (w, _) in docs[0][2].items()},
        'policy_windows': {k: [dict(p) for p in w] for k, (w, _) in docs[1][2].items()},
        'compare_queries': {
            k: {
                'rule_window': [dict(p) for p in w],
                'policy_shortlist': [dict(p) for p in sel],
            }
            for k, (w, sel, _) in queries.items()
        },
        'skipped_multipage_rule_windows': [
            dict(input=k, pages=[p['page'] for p in w], starts=[p['start'] for p in w], ends=[p['end'] for p in w])
            for k, (w, _) in docs[0][2].items() if len(w) != 1
        ],
    }
    (OUT / 'plan_meta.json').write_text(json.dumps(plan_meta, indent=2), encoding='utf8')

    print(f'PHASE30_START jobs={len(batch)} plan_s={t_plan:.3f} pid={os.getpid()}', flush=True)
    t_inf0 = time.monotonic()
    local.main(batch, '30', engine.schema, max_tokens=1024, folder=OUT)
    t_inf = time.monotonic() - t_inf0

    lines = (OUT / '30-local.jsonl').read_bytes().splitlines()
    rows = {}
    for (meta, _), line in zip(batch, lines, strict=True):
        row = json.loads(line)
        if any(row.get(k) != v for k, v in meta.items()) or row['model'] != 'LFM3':
            raise ValueError('Response mismatch')
        rows[meta['input']] = row

    t_eval0 = time.monotonic()
    raw_review = engine.evaluate(pair, rows)
    guarded_review = guarded(raw_review)
    t_eval = time.monotonic() - t_eval0

    (OUT / 'review_unguarded.json').write_text(json.dumps(raw_review, indent=2), encoding='utf8')
    (OUT / 'review.json').write_text(json.dumps(guarded_review, indent=2), encoding='utf8')
    timing = {
        'plan_seconds': round(t_plan, 3),
        'inference_seconds': round(t_inf, 3),
        'eval_seconds': round(t_eval, 3),
        'total_seconds': round(time.monotonic() - t0, 3),
        'rows_written': len(lines),
        'avg_seconds_per_job': round(t_inf / max(1, len(lines)), 3),
        'provider_env_available': {
            'GROQ_API_KEY': bool(os.environ.get('GROQ_API_KEY')),
            'GEMINI_API_KEY': bool(os.environ.get('GEMINI_API_KEY')),
        },
    }
    (OUT / 'timing.json').write_text(json.dumps(timing, indent=2), encoding='utf8')
    print(f'PHASE30_DONE {json.dumps(timing)}', flush=True)


if __name__ == '__main__':
    main()
