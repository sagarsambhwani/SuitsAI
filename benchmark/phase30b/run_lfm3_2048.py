"""Controlled LFM3 experiment: ONLY compare max_tokens changed from 1024 to 2048."""
from hashlib import sha256
import json
from pathlib import Path
import time

from benchmark.phase26l import local
from benchmark.phase28 import engine

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
OUT = ROOT / 'data' / 'phase30b'
EXPECTED_SUBSET_SHA = '0cdb794a6908e957c50ccc843fbe95830e174c82e3d0744c6c5186333b0c5c44'


def main():
    subset_raw = (HERE / 'subset.json').read_bytes()
    actual_sha = sha256(subset_raw).hexdigest()
    if EXPECTED_SUBSET_SHA and actual_sha != EXPECTED_SUBSET_SHA:
        raise ValueError(f'subset hash drift: {actual_sha}')
    subset = json.loads(subset_raw.decode('utf8'))
    compare_keys = {x['input'] for x in subset['items'] if x['stage'] == 'compare'}

    batch_rows = [json.loads(l) for l in (P30_DATA / 'batch.jsonl').read_bytes().splitlines()]
    selected = [(r['meta'], r['params']) for r in batch_rows if r['meta']['input'] in compare_keys]
    assert len(selected) == len(compare_keys), f'{len(selected)} vs {len(compare_keys)}'
    # Preserve deterministic order from subset.json
    order = {x['input']: i for i, x in enumerate(subset['items']) if x['stage'] == 'compare'}
    selected.sort(key=lambda mp: order[mp[0]['input']])

    OUT.mkdir(parents=True, exist_ok=True)
    out_jsonl = OUT / '30b-lfm3-2048-local.jsonl'
    if out_jsonl.exists():
        raise FileExistsError(out_jsonl)

    print(f'PHASE30B_LFM3_2048_START calls={len(selected)} max_tokens=2048 ctx=8192', flush=True)
    t0 = time.monotonic()
    local.main(selected, '30b-lfm3-2048', engine.schema, max_tokens=2048, folder=OUT)
    elapsed = time.monotonic() - t0
    timing = {
        'experiment': 'lfm3_compare_max_tokens_2048',
        'changed_parameter': 'max_tokens: 1024 -> 2048',
        'unchanged_settings': 'context=8192, Vulkan1, -ngl 99, temperature=0, seed=26, same prompts/schemas/weights',
        'subset_sha256': actual_sha,
        'calls': len(selected),
        'wall_seconds': round(elapsed, 3),
        'avg_seconds_per_call': round(elapsed / max(1, len(selected)), 3),
    }
    (OUT / 'lfm3_2048_timing.json').write_text(json.dumps(timing, indent=2), encoding='utf8')
    print(f'PHASE30B_LFM3_2048_DONE {json.dumps(timing)}', flush=True)


if __name__ == '__main__':
    main()
