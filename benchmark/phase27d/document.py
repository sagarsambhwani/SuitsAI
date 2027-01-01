"""Whole-document candidate extraction. This module only runs local inference."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.phase27c.pipeline import plan, decode, SCHEMA, ingest, local


def prepare(path,raw):
    digest,groups,batch = plan(path,raw,None)
    pages = [p.text for p in ingest(path,raw).read()]
    keys = list(dict.fromkeys(groups['adjacent']['keys']))
    return digest,pages,{k:batch[k] for k in keys}


def reconcile(entries):
    """Merge identical citations. Link but never combine different readings."""
    sites = []
    for key,item in entries:
        action = item['action']
        site = next((s for s in sites if s['action']==action),None)
        if site is None:
            site = dict(action=action,variants=[],overlaps=[])
            sites.append(site)
        variant = next((v for v in site['variants'] if v['fields']==item),None)
        if variant is None:
            variant = dict(fields=item,windows=[])
            site['variants'].append(variant)
        if key not in variant['windows']:
            variant['windows'].append(key)
    sites.sort(key=lambda s: tuple(s['action'][k] for k in ('page','start','end')))
    for i,site in enumerate(sites):
        a = site['action']
        for j in range(i+1,len(sites)):
            b = sites[j]['action']
            if b['page']!=a['page'] or b['start']>=a['end']:
                break
            site['overlaps'].append(j)
            sites[j]['overlaps'].append(i)
    for site in sites:
        site['disagreement'] = len(site['variants'])>1 or bool(site['overlaps'])
    return sites


def report(doc,rows,limit=None):
    digest,pages,batch = doc
    selected = list(batch)[:limit]
    masks = [bytearray(len(p)) for p in pages]
    entries,invalid,empty,rejected = [],[],[],[]
    for key in selected:
        parts,_ = batch[key]
        row = rows.get(key)
        if row is not None and row.get('input')!=key:
            raise ValueError('Window mismatch')
        items = decode(parts,row,pages) if row is not None else None
        if items is None:
            invalid.append(key)
            continue
        if not items:
            empty.append(key)
        for p in parts:
            masks[p['page']-1][p['start']:p['end']] = bytes([1])*(p['end']-p['start'])
        for item in items:
            if item is None:
                rejected.append(key)
            else:
                entries.append((key,item))
    unseen = [sum(not bit and not char.isspace() for char,bit in zip(p,m,strict=True))
              for p,m in zip(pages,masks,strict=True)]
    sites = reconcile(entries)
    variants = sum(len(site['variants']) for site in sites)
    return dict(source=digest,status='unreviewed_candidates',pages=len(pages),
                covered_pages=sum(n==0 for n in unseen),unseen_by_page=unseen,
                available=len(batch),selected=len(selected),skipped=len(batch)-len(selected),
                invalid=invalid,empty=empty,rejected=rejected,duplicates=len(entries)-variants,
                disagreements=sum(s['disagreement'] for s in sites),sites=sites)


def extract(path,output):
    if output.exists():
        raise FileExistsError(output)
    doc = prepare(path.name,path.read_bytes())
    jobs = [(dict(case=i,input=k),params) for i,(k,(_,params)) in enumerate(doc[2].items(),1)]
    with TemporaryDirectory() as folder:
        local.main(jobs,'27d',SCHEMA,max_tokens=1024,folder=folder)
        lines = (Path(folder)/'27d-local.jsonl').read_bytes().splitlines()
    rows = {}
    for line,(meta,_) in zip(lines,jobs,strict=True):
        row = json.loads(line)
        if row['input']!=meta['input']:
            raise ValueError('Input drift')
        rows[row['input']] = row
    with output.open('x',encoding='utf8') as f:
        json.dump(report(doc,rows),f,indent=2)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description='Local whole-document duty candidates')
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    extract(args.source,args.output)
