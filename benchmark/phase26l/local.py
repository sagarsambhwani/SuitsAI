"""Local-only evidence extraction. No application or model files are changed."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.request as http

from benchmark.phase26k.run import SHA, LAB
from .task import jobs, SCHEMA


def main(batch=None, phase='26l', schema=SCHEMA, *, max_tokens=300, folder=Path('downloads')):
    rows = list(jobs() if batch is None else batch)
    model = Path(os.environ['OLLAMA_MODELS'])/'blobs'/('sha256-'+SHA)
    with model.open('rb') as f:
        h = hashlib.sha256()
        for buf in iter(lambda:f.read(1048576), b''):
            h.update(buf)
        if h.hexdigest()!=SHA:
            raise ValueError('Unexpected weights')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port = s.getsockname()[1]
    key = os.urandom(24).hex()

    def call(route, data=None):
        req = http.Request(f'http://127.0.0.1:{port}/'+route,
                           data=json.dumps(data).encode() if data else None,
                           headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        with http.build_opener(http.ProxyHandler({})).open(req, timeout=180) as f:
            return json.load(f)

    args = [str(LAB/'runtime/vulkan/llama-server.exe'), '-m', str(model),
            '--offline','--no-mmproj','--host','127.0.0.1','--port',str(port),
            '--no-webui','-np','1','--reasoning','off','--no-context-shift',
            '--device','Vulkan1','-ngl','99','-c','8192','-b','256','-ub','128',
            '-t','3','--no-warmup','--no-cont-batching']
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    with (folder/f'{phase}-local.log').open('wb') as log, (folder/f'{phase}-local.jsonl').open('x') as out:
        proc = subprocess.Popen(args, stdout=log, stderr=log, env=dict(os.environ, LLAMA_API_KEY=key),
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError('Server stopped')
                try:
                    if call('health')['status']=='ok':
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError()
            for meta,params in rows:
                body = dict(params,max_tokens=max_tokens,response_format=dict(type='json_object',schema=schema(meta) if callable(schema) else schema))
                result = call('v1/chat/completions', body)['choices'][0]
                row = dict(meta,model='LFM3',done_reason=result['finish_reason'],
                           raw=result['message']['content'])
                print(json.dumps(row),file=out,flush=True)
                print(meta['case'],meta.get('arm',phase),flush=True)
        finally:
            proc.terminate()
            proc.wait()


if __name__=='__main__':
    main()
