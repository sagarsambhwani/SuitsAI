"""Trace selected timeline facts in independent text and actual page-local choices."""
import json
import re
import pymupdf
from benchmark.phase23.ingestion import HERE, SOURCES, read, ingest, units

# Diagnostic probes after reading the PDFs. These are not blind labels.
PROBES = [
    ('19846',1,'effective',['january 1, 2027']),
    ('19846',6,'third_party_start',['76m.', 'third-party breach']),
    ('19846',7,'third_party_end',['within five calendar days from the date of its occurrence']),
    ('19846',7,'response',['76q.', '45 calendar days','60 calendar days']),
    ('19846',7,'credit_start',['76r.', 'credit card','shadow reversal']),
    ('19846',8,'credit_end',['within five calendar days from the date of receipt of notification']),
    ('0ed79',1,'effective',['effective immediately']),
    ('0ed79',3,'transaction_clock',['4.5.', 'day of transaction']),
    ('0ed79',3,'atm_start',['cash not dispensed','t + 5','100/-']),
    ('0ed79',4,'atm_end',['credit of the account holder']),
    ('9e198',20,'older_shadow',['shadow credit','10 working days']),
    ('80f9f',22,'later_shadow',['shadow credit','10 working days']),
    ('9e198',21,'older_response',['maximum of 90 days']),
    ('80f9f',23,'later_response',['maximum of 90 days']),
    ('774a8',5,'other_shadow',['shadow credit','8 working days']),
    ('461ad',12,'complaint_clock',['5 calendar days from the date of receipt of the complaint']),
    ('6132a',8,'complaint_clock',['5 working days from the receipt of the complaint']),
]


def contains(text, anchors):
    compact = lambda t: re.sub(r'\s+','',t.casefold())
    return all(compact(a) in compact(text) for a in anchors)


if __name__ == '__main__':
    observations = []
    for source in SOURCES:
        cases = [c for c in PROBES if c[0] == source['id']]
        if not cases:
            continue
        data = read(source)
        pages = ingest('doc.pdf',data).read()
        with pymupdf.open(stream=data,filetype='pdf') as other:
            for key,num,case,anchors in cases:
                page = pages[num-1]
                row = dict(id=key,page=num,case=case,
                           independent=contains(other[num-1].get_text(),anchors),
                           text=contains(page.text,anchors),
                           suggested=any(contains(p.text,anchors) for p in units(page)))
                observations.append(row)
                print(case,row['independent'],row['text'],row['suggested'])
    (HERE/'trace.json').write_text(json.dumps(observations,indent=2)+'\n')
