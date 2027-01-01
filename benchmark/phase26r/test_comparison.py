import json
from pathlib import Path
import pytest
from benchmark.phase26r.audit import HERE, assess, totals, audit, manifest, locate


def test_same_value_wrong_category():
    ref = manifest()['cases'][2]
    wrong = 'Large-Deposit Threshold, 12 CFR 229.13(b). $6,725'
    right = 'New-Account Amount, 12 CFR 229.13(a)(1)(ii). $6,725'
    source = dict(regulation=right+' '+wrong,policy='Over $6,725')
    reply = dict(rule_quote=wrong,policy_quote=source['policy'],verdict='aligned')
    row = assess(source,ref,dict(raw=json.dumps(reply),done_reason='stop'))
    assert row['rule_span'] is None and row['policy_span']
    assert totals([row])['unsupported_alignment']==1
    assert locate('$2750','$275','$275',0) is None


def test_archive():
    for name,data in json.loads((HERE/'results.json').read_bytes()).items():
        assert len(data['cases'])==9
        assert totals(data['cases'])==data['totals']
        for row,ref in zip(data['cases'],manifest()['cases'],strict=True):
            assert (row['bank'],row['expected'])==(ref[0],ref[5])


def test_full_replay():
    if not all((Path('downloads')/f'26r-{name}.jsonl').exists() for name in ('local','groq')):
        pytest.skip('Requires private run archive')
    if not all((Path('downloads')/(k+'.pdf')).exists() for k in manifest()['sources']):
        pytest.skip('Requires original public PDFs')
    assert audit()==json.loads((HERE/'results.json').read_bytes())
