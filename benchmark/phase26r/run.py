"""One comparison per public PDF pair. Keep all reference labels out of prompts."""
import hashlib
import json
from pathlib import Path
import sys
import pymupdf
from benchmark.phase26l import hosted, local

HERE = Path(__file__).parent
LABELS = ['aligned','gap','insufficient']
FIELDS = dict(verdict=dict(type='string',enum=LABELS),rule_quote=dict(type='string'),
              policy_quote=dict(type='string'))
SCHEMA = dict(type='object',properties=FIELDS,required=list(FIELDS),additionalProperties=False)
PROMPT = """Compare only the named dollar parameter in the bank wording against the supplied
Regulation CC thresholds effective July 1, 2025. Treat the bank text as if carried
forward unchanged. Minimum Amount refers to the initial check amount available
on the next business day. Cash withdrawal, large deposits and new accounts are
separate parameters. Use aligned for the same amount on the same parameter,
gap for an explicit different amount on that parameter, insufficient when the
parameter is not established. Do not infer current legal compliance.
Return JSON with verdict, rule_quote (copy the whole relevant table row including
its name and amount), policy_quote (copy a short continuous phrase with the bank's
amount, even for an unrelated parameter). Both quotes must be verbatim."""
sha = lambda data: hashlib.sha256(data).hexdigest()


def manifest():
    data = (HERE/'cases.json').read_text()
    if sha(data.encode())!='f35e8ff0951efcf2d9de90148e85d6cde96c81ab145db6f4057e3a0064b53d92':
        raise ValueError('Changed references')
    return json.loads(data)


def passages(folder=Path('downloads'), spec=None):
    spec = manifest() if spec is None else spec
    pages = {}
    for key,source in spec['sources'].items():
        raw = (folder/(key+'.pdf')).read_bytes()
        if sha(raw)!=source['sha256']:
            raise ValueError('Changed PDF '+key)
        with pymupdf.open(stream=raw,filetype='pdf') as doc:
            for name,p,*_ in [['rule',*spec['rule']],*spec['cases']]:
                if key==name:
                    pages[key,p] = ' '.join(doc[p-1].get_text().split())
    page,start,end = spec['rule']
    rule = pages['rule',page][start:end]
    for name,p,a,b,topic,*_ in spec['cases']:
        yield dict(parameter=topic,regulation=rule,rule_page=page,
                   policy=pages[name,p][a:b],policy_page=p)


def job(i,source):
    messages = [dict(role='system',content=PROMPT),
                dict(role='user',content=json.dumps(source))]
    params = dict(messages=messages,temperature=0,seed=26)
    return dict(case=i,input=sha(json.dumps(params,sort_keys=True).encode())),params


if __name__=='__main__':
    runner = {'local':local,'groq':hosted}[sys.argv[1]]
    runner.main([job(i,x) for i,x in enumerate(passages(),1)],'26r',SCHEMA)
