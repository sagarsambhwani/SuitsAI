"""Optional matched six-window subset. Never send arbitrary files."""
import getpass
import json
import os
from pathlib import Path
import time

import httpx
from .run import panel, jobs, SCHEMA

MODEL = 'gemini-4-hydrogen'
URL = 'https://generativelanguage.googleapis.com/v1beta/models/'+MODEL


def main(batch=None,phase='27c',schema=SCHEMA):
    if batch is None:
        batch = list(jobs(panel(),subset=True))
    key = os.environ.get('GEMINI_API_KEY') or getpass.getpass('Gemini access: ')
    with httpx.Client(headers={'x-goog-api-key':key.strip()},trust_env=False,timeout=90) as client:
        info = client.get(URL)
        print('model metadata',info.status_code,flush=True)
        if info.status_code!=200 or 'generateContent' not in info.json()['supportedGenerationMethods']:
            raise RuntimeError('Model unavailable')
        with Path(f'downloads/{phase}-gemini.jsonl').open('x') as out:
            for i,(meta,params) in enumerate(batch):
                if i:
                    time.sleep(13)
                system,user = params['messages']
                config = dict(maxOutputTokens=1024,temperature=0,responseMimeType='application/json',
                              responseJsonSchema=schema(meta) if callable(schema) else schema,thinkingConfig=dict(thinkingLevel='low'))
                body = dict(systemInstruction=dict(parts=[dict(text=system['content'])]),
                            contents=[dict(role='user',parts=[dict(text=user['content'])])],
                            generationConfig=config)
                response = client.post(URL+':generateContent',json=body)
                data = response.json()
                row = dict(meta,model=MODEL,status=response.status_code)
                if response.status_code==200:
                    choice = (data.get('candidates') or [{}])[0]
                    finish = choice.get('finishReason','unknown')
                    parts = choice.get('content',{}).get('parts',[])
                    row.update(raw=''.join(p.get('text','') for p in parts if not p.get('thought')),
                               done_reason='stop' if finish=='STOP' else finish,
                               version=data.get('modelVersion'),usage=data.get('usageMetadata'))
                else:
                    row['error'] = data.get('error',{}).get('status')
                print(json.dumps(row),file=out,flush=True)
                print(i+1,row['status'],row.get('done_reason'),flush=True)
                if row['status']!=200:
                    break


if __name__=='__main__':
    main()
