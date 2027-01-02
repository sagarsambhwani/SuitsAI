"""Controlled LFM3 16k context check on the 4 Phase 30 truncated compare calls."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request as http

from benchmark.phase26k.run import LAB, SHA
from benchmark.phase28 import engine

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
OUT = ROOT / 'data' / 'phase30b'
TARGETS = ('4e6f20a8', '2b48e607', 'aa5910c1', 'e22e3928')


def main():
    batch_rows = [json.loads(l) for l in (P30_DATA / 'batch.jsonl').read_bytes().splitlines()]
    selected = []
    for pref in TARGETS:
        hit = next(r for r in batch_rows if r['meta']['stage'] == 'compare' and r['meta']['input'].startswith(pref))
        selected.append((hit['meta'], hit['params'], hit['schema']))

    model = Path(os.environ['OLLAMA_MODELS']) / 'blobs' / ('sha256-' + SHA)
    with model.open('rb') as f:
        h = hashlib.sha256()
        for buf in iter(lambda: f.read(1048576), b''):
            h.update(buf)
        if h.hexdigest() != SHA:
            raise ValueError('Unexpected weights')

    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    key = os.urandom(24).hex()

    def call(route, data=None):
        req = http.Request(
            f'http://127.0.0.1:{port}/' + route,
            data=json.dumps(data).encode() if data else None,
            headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
        )
        with http.build_opener(http.ProxyHandler({})).open(req, timeout=240) as f:
            return json.load(f)

    args = [
        str(LAB / 'runtime/vulkan/llama-server.exe'), '-m', str(model),
        '--offline', '--no-mmproj', '--host', '127.0.0.1', '--port', str(port),
        '--no-webui', '-np', '1', '--reasoning', 'off', '--no-context-shift',
        '--device', 'Vulkan1', '-ngl', '99', '-c', '16384', '-b', '256', '-ub', '128',
        '-t', '3', '--no-warmup', '--no-cont-batching',
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    out_file = OUT / '30b-lfm3-16k-local.jsonl'
    if out_file.exists():
        raise FileExistsError(out_file)
    t0 = time.monotonic()
    with (OUT / '30b-lfm3-16k-local.log').open('wb') as log, out_file.open('w', encoding='utf8') as out:
        proc = subprocess.Popen(args, stdout=log, stderr=log, env=dict(os.environ, LLAMA_API_KEY=key),
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError('Server stopped')
                try:
                    if call('health')['status'] == 'ok':
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError()
            for idx, (meta, params, schema) in enumerate(selected, 1):
                ct0 = time.perf_counter()
                body = dict(params, max_tokens=4096, response_format=dict(type='json_object', schema=schema))
                res = call('v1/chat/completions', body)
                choice = res['choices'][0]
                usage = res.get('usage', {})
                row = dict(
                    meta, model='LFM3-16k', ctx=16384, max_tokens=4096,
                    done_reason=choice['finish_reason'], raw=choice['message']['content'],
                    prompt_tokens=usage.get('prompt_tokens'), completion_tokens=usage.get('completion_tokens'),
                    elapsed=round(time.perf_counter() - ct0, 3),
                )
                out.write(json.dumps(row) + '\n')
                out.flush()
                print(f'  [{idx}/{len(selected)}] {meta["input"][:8]} dr={row["done_reason"]} out={row["completion_tokens"]} {row["elapsed"]}s', flush=True)
        finally:
            proc.terminate()
            proc.wait()
    print(f'LFM3_16K_DONE wall={time.monotonic()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
