from collections import Counter
from benchmark.phase23.ingestion import HERE, SOURCES, read
import json


def load(name):
    return [json.loads(s) for s in (HERE/(name+'.jsonl')).read_text().splitlines()]


def summarize():
    data=load('ingestion')
    assert len(data)==len(SOURCES)==len({p['sha256'] for p in SOURCES})==60
    for source,doc in zip(SOURCES,data):
        read(source)
        assert source['id']==doc['id'] and source['pages']==doc['pages']
        if doc['accepted']:
            assert len(doc['details'])==doc['pages']
    for group in ['rbi','older','later','all']:
        docs=[d for d in data if d['group']==group or group=='all']
        pp=[p for d in docs for p in d.get('details',[])]
        print(group,len(docs),sum(d['accepted'] for d in docs),sum(d['pages'] for d in docs),len(pp),
              'no units',sum(not p['units'] for p in pp),
              'ref under 95%',sum(p['shared']<p['ref_words']*.95 for p in pp),
              'tokens',round(sum(p['shared'] for p in pp)/sum(p['ref_words'] for p in pp),4),
              'unit chars',round(sum(p['exposed'] for p in pp)/sum(p['chars'] for p in pp),4))
    print('rejected',[(d['id'],d['reason']) for d in data if not d['accepted']])
    for d in data[:2]:
        print(d['id'],[(p['page'],p['units'],p['chars']) for p in d['details']])


if __name__=='__main__':
    summarize()
    rows=load('replay')
    print(Counter(r['status'] for r in rows))
    assert len(rows)==len({(r['bank'],r['case']) for r in rows})==48
    print(Counter(r.get('opinion') for r in rows))
