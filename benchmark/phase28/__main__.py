"""Private PDF pair to a local review folder."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from benchmark.phase26l import local
from .engine import plan, jobs, schema, evaluate
from .view import page, section
from .release import guarded


def run(rule,policy,destination):
    if destination.exists():
        raise FileExistsError(destination)
    pair = plan(rule.read_bytes(),policy.read_bytes())
    batch = list(jobs(pair))
    with TemporaryDirectory() as work:
        local.main(batch,'28',schema,max_tokens=1024,folder=work)
        lines = (Path(work)/'28-local.jsonl').read_bytes().splitlines()
    rows = {}
    for (meta,_),line in zip(batch,lines,strict=True):
        row = json.loads(line)
        if any(row.get(k)!=v for k,v in meta.items()) or row['model']!='LFM3':
            raise ValueError('Response mismatch')
        rows[meta['input']] = row
    result = guarded(evaluate(pair,rows))
    destination.mkdir(parents=True)
    (destination/'review.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    title = rule.name+' vs '+policy.name
    (destination/'review.html').write_text(page([section(title,result)],'LFM3'),encoding='utf8')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description='Local two-PDF policy review')
    for key in ('rule','policy','destination'):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    run(args.rule,args.policy,args.destination)
