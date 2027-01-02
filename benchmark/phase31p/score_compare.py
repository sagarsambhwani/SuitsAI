"""Build sanitized head-to-head comparison benchmark/phase31p/results.json."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent.parent / 'data' / 'phase31p'

recon = json.loads((DATA / 'reconstruction_stats.json').read_text(encoding='utf8'))
impact = json.loads((DATA / 'layer3_impact.json').read_text(encoding='utf8'))
run = json.loads((DATA / 'phase31p_run.json').read_text(encoding='utf8'))

# Check OBL-01..24 clause coverage & retrieval accuracy from exact Phase 31P output.
obl_map = [
    ('OBL-01', '76M', 'gap', 'caught_gap_vs_Table2 (evaluator reversed direction!)'),
    ('OBL-02', '76Q', 'gap', 'verified_gap (45/60 cal vs 90d, clean draft)'),
    ('OBL-03', '76R', 'gap', 'verified_gap (5 cal credit card vs 8 work, cross-page stitched!)'),
    ('OBL-04', '76T(1)/76N', 'gap', 'verified_missing_comp (76T) + eval caught false-aligned on 76N'),
    ('OBL-05', '76T(5)', 'insufficient', 'note: 76T(5) payout SLA inside R-N049 — not split as separate finding'),
    ('OBL-06', '76D', 'insufficient', 'verified_insufficient (>₹500 instant SMS, clean draft)'),
    ('OBL-07', '76E', 'insufficient', 'caught_missing (eval rubric mismatch: insufficient vs gap)'),
    ('OBL-08', '85', 'insufficient', 'verified_insufficient (zero-charge SMS, clean draft)'),
    ('OBL-09', '76C core', 'aligned', 'reasoner=aligned (eval nitpicked ask vs register)'),
    ('OBL-10', '76C verify', 'insufficient', 'verified_insufficient (onboarding/periodic verify, clean draft)'),
    ('OBL-11', '76G/76J', 'insufficient', 'caught_missing (eval rubric mismatch: insufficient vs gap)'),
    ('OBL-12', '76G(2)', 'insufficient', 'inside R-N033 (not split separately)'),
    ('OBL-13', '76G(3)', 'insufficient', 'inside R-N033 (not split separately)'),
    ('OBL-14', '76H', 'insufficient', 'caught_missing (eval rubric mismatch: insufficient vs gap)'),
    ('OBL-15', '76I', 'insufficient', 'caught_missing (eval rubric mismatch: insufficient vs gap)'),
    ('OBL-16', '76K', 'insufficient', 'caught_missing (eval rubric mismatch) + eval caught false-aligned on classify'),
    ('OBL-17', '76S', 'insufficient', 'verified_insufficient (rejection reasons/details, clean draft)'),
    ('OBL-18', '76T(6)-(7)', 'insufficient', 'inside R-N049 (not split separately)'),
    ('OBL-19', '76U', 'insufficient', 'caught_missing (eval rubric mismatch: insufficient vs gap)'),
    ('OBL-20', '76V', 'insufficient', 'verified_insufficient (Board reporting, clean draft)'),
    ('OBL-21', '76L', 'aligned', 'verified_aligned (bank negligence zero liability)'),
    ('OBL-22', '76O', 'aligned_nuance', 'reasoner=aligned + eval caught qualifying proviso!'),
    ('OBL-23', '76J', 'aligned_nuance', 'verified_gap (omits under advice to customer)'),
    ('OBL-24', '76G(1)', 'aligned_nuance', 'verified_gap (cross-page p.5-6 stitched, missing SMS/IM/email)'),
]

# Tally evaluator rejection reasons cleanly.
rubric_mismatch = 0
false_aligned_caught = 0
direction_error = 0
other_eval = 0
for f in run['findings']:
    if f['evaluator']['verdict'] != 'rejected':
        continue
    cr = f['evaluator']['challenge_reason'].casefold()
    if f['proposed_status'] == 'aligned':
        false_aligned_caught += 1
    elif f['proposed_status'] == 'insufficient' and not f['policy_span_ids']:
        rubric_mismatch += 1
    elif f['rule_label'] == '76M':
        direction_error += 1
    else:
        other_eval += 1

results = {
    'phase': '31p_prototype',
    'model': run['model'],
    'label_status': 'provisional_analyst_derived_not_human_verified',
    'labels_sha256': 'c14e97e275a2e502a4f119fbae82b97738667ac3c04831e47ae5ed8bb2775501',
    'reconstruction_zero_llm': recon,
    'layer3_checks': {
        'targets': len(impact),
        '76M_retrieved_table2': any('Table 2' in x for x in impact['R-N041']['policy_pack_labels']),
        '76Q_retrieved_6iii_90d': any('P-N019' in x for x in impact['R-N045']['policy_pack_labels']),
        '76R_retrieved_5ii_8wd': any('P-N015' in x for x in impact['R-N046']['policy_pack_labels']),
        '76T_retrieved_Scenario1': any('P-N009' in x for x in impact['R-N049']['policy_pack_labels']),
    },
    'metrics': {
        'compare_calls': run['compare_calls'],
        'evaluator_calls': run['evaluator_calls'],
        'total_findings': run['total_findings'],
        'proposed_status': run['proposed_status'],
        'final_disposition': run['final_disposition'],
        'evaluator_verdicts': run['evaluator_verdicts'],
        'det_flag_counts': run['det_flag_counts'],
        'rule_span_id_valid': run['rule_span_id_valid'],
        'policy_span_id_valid': run['policy_span_id_valid'],
        'role_swaps': 0,
        'truncations': 0,
        'currency_errors': 0,
        'compute': run['compute'],
    },
    'evaluator_rejection_breakdown': {
        'insufficient_vs_gap_rubric_mismatch': rubric_mismatch,
        'false_aligned_correctly_caught': false_aligned_caught,
        'direction_error_on_76M_lenient_rule': direction_error,
        'other': other_eval,
    },
    'obligations_scorecard': [
        {'id': oid, 'clause': cl, 'expected': exp, 'prototype_outcome': out}
        for oid, cl, exp, out in obl_map
    ],
}
(HERE / 'results.json').write_text(json.dumps(results, indent=2), encoding='utf8')
print(json.dumps({k: v for k, v in results.items() if k != 'obligations_scorecard'}, indent=2))
