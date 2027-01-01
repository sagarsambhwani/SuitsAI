"""Only frozen public prompts go to the hosted provider."""
import getpass
import json
import os
from pathlib import Path
import time

import httpx
from benchmark.phase26groq.run import MODEL, call
from .task import jobs, SCHEMA


def main(batch=None, phase='26l', schema=SCHEMA, *, model=MODEL, effort='none', record_invalid=False,
         max_completion_tokens=300):
    prompts = list(jobs() if batch is None else batch)
    token = os.environ.get('GROQ_API_KEY') or getpass.getpass('Groq access: ')
    folder = Path('downloads')
    folder.mkdir(exist_ok=True)
    with httpx.Client(headers={'Authorization':'Bearer '+token.strip()},
                      trust_env=False, timeout=90) as client, (folder/f'{phase}-groq.jsonl').open('x') as out:
        prior = folder/f'{phase}-groq-initial.jsonl'
        start = 0
        if prior.exists():
            rows = list(map(json.loads,prior.read_bytes().splitlines()))
            if rows[-1].get('status')!=429:
                raise ValueError('Unexpected interruption')
            for row in rows[:-1]:
                meta = prompts[start][0]
                if row.get('status')!=200 or row.get('model')!=model or any(row[k]!=v for k,v in meta.items()):
                    raise ValueError('Prompt mismatch')
                print(json.dumps(row),file=out,flush=True)
                start += 1
        for i,(meta,params) in enumerate(prompts[start:]):
            if i:
                time.sleep(7)
            body = dict(params,model=model,max_completion_tokens=max_completion_tokens,reasoning_effort=effort,
                        response_format=dict(type='json_schema',json_schema=dict(
                            name='roles',strict=True,schema=schema(meta) if callable(schema) else schema)))
            row = call(client,dict(meta,model=model),body)
            for attempt in range(3):
                if row.get('status')!=429:
                    break
                with (folder/'limits.jsonl').open('a') as log:
                    print(json.dumps(row),file=log)
                time.sleep(35*(attempt+1))
                row = call(client,dict(meta,model=model),body)
            print(json.dumps(row),file=out,flush=True)
            print(i+1,row.get('status'),row.get('done_reason'),flush=True)
            if record_invalid and row.get('status')==400 and row.get('provider_code')=='json_validate_failed':
                continue
            if 'error' in row:
                raise RuntimeError('Incomplete hosted run')


if __name__=='__main__':
    main()
