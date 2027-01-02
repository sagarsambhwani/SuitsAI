"""Score the unchanged Phase 30 baseline output without modifying engine or labels."""
from collections import Counter
import json
from pathlib import Path
import re

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = ROOT / 'data' / 'phase30'


def norm(s):
    s = s.replace('\u2019', "'").replace('\u2018', "'").replace('\u2010', '-').replace('\u2013', '-')
    s = re.sub(r'-\s+', '-', s)
    return re.sub(r'\s+', ' ', s).casefold().strip()


def find_span(pages, anchor):
    """Locate anchor in normalized page text; return list of (page, raw_start, raw_end)."""
    target = norm(anchor)
    hits = []
    for pno, text in enumerate(pages, 1):
        # Simple casefold/whitespace-collapsed regex for locating exact raw offsets.
        tokens = [re.escape(t) for t in target.split()]
        pat = r'\s+'.join(tokens).replace(r"\'", r"['\u2019\u2018]").replace(r'\-', r'[-\u2010\u2013]\s*')
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            hits.append((pno, m.start(), m.end()))
    return hits


def overlaps(a_start, a_end, b_start, b_end):
    return max(a_start, b_start) < min(a_end, b_end)


def summarize_extraction(name, ext):
    return {
        'pages': ext['pages'],
        'covered_pages': ext['covered_pages'],
        'unseen_nonws_total': sum(ext['unseen_by_page']),
        'unseen_by_page': ext['unseen_by_page'],
        'available_windows': ext['available'],
        'selected_windows': ext['selected'],
        'invalid_windows': len(ext['invalid']),
        'empty_windows': len(ext['empty']),
        'rejected_items': len(ext['rejected']),
        'duplicates': ext['duplicates'],
        'disagreements': ext['disagreements'],
        'sites': len(ext['sites']),
    }


def main():
    labels = json.loads((HERE / 'labels.json').read_text(encoding='utf8'))
    plan = json.loads((DATA / 'plan_meta.json').read_text(encoding='utf8'))
    timing = json.loads((DATA / 'timing.json').read_text(encoding='utf8'))
    raw_rev = json.loads((DATA / 'review_unguarded.json').read_text(encoding='utf8'))
    grd_rev = json.loads((DATA / 'review.json').read_text(encoding='utf8'))

    rows_by_input = {}
    done_reasons = Counter()
    stage_reasons = {}
    for line in (DATA / '30-local.jsonl').read_bytes().splitlines():
        r = json.loads(line)
        rows_by_input[r['input']] = r
        done_reasons[r.get('done_reason')] += 1
        stage_reasons.setdefault(r['stage'], Counter())[r.get('done_reason')] += 1

    # Re-read exact pypdf pages via unchanged ingest so offset checks are exact.
    from benchmark.phase27c.pipeline import ingest
    rule_pdf = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
    policy_pdf = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')
    rule_pages = [p.text for p in ingest(rule_pdf.name, rule_pdf.read_bytes()).read()]
    policy_pages = [p.text for p in ingest(policy_pdf.name, policy_pdf.read_bytes()).read()]

    # Flag frequency & status matrices.
    def stats(rev):
        proposed = Counter(f['proposed'] for f in rev['findings'])
        final = Counter(f['status'] for f in rev['findings'])
        flags = Counter(fl for f in rev['findings'] for fl in f['flags'])
        cmp_none = sum(1 for c in rev['comparisons'] if c['count'] is None)
        cmp_zero = sum(1 for c in rev['comparisons'] if c['count'] == 0)
        return {
            'total_findings': len(rev['findings']),
            'proposed': dict(proposed),
            'final': dict(final),
            'flag_counts': dict(flags.most_common()),
            'compare_invalid': cmp_none,
            'compare_empty': cmp_zero,
            'uncovered_sites': len(rev['uncovered']),
            'total_rule_sites': len(rev['rule']['sites']),
            'review_rate': round(final.get('review', 0) / max(1, len(rev['findings'])), 4),
            'insufficient_final_rate': round(final.get('insufficient', 0) / max(1, len(rev['findings'])), 4),
        }

    # Check pypdf spacing artifacts in rule & policy.
    artifacts = {}
    for label, pages in (('rule', rule_pages), ('policy', policy_pages)):
        joined = '\n'.join(pages)
        artifacts[label] = {
            'hyphen_space_splits': len(re.findall(r'[A-Za-z]+-\s+[a-z]+', joined)),
            'midword_space_suspects': re.findall(r'\b(?:EBT s|t he|D irections|M echanisms|c omplaints|f raudulent|p rompt|i mmediate|d eficiency|s upporting)\b', joined),
        }

    # Trace every provisional obligation through ingestion -> extraction -> compare eligibility -> retrieval -> findings.
    # Map site index -> finding list (unguarded and guarded).
    raw_by_site = {}
    for i, f in enumerate(raw_rev['findings']):
        for sid in f['links']['rule']:
            raw_by_site.setdefault(sid, []).append((i, f))
    grd_by_site = {}
    for i, f in enumerate(grd_rev['findings']):
        for sid in f['links']['rule']:
            grd_by_site.setdefault(sid, []).append((i, f))

    obligations_trace = []
    for o in labels['obligations']:
        hits = find_span(rule_pages, o['rule_anchor'])
        single_cmp_windows = []
        skipped_multi_windows = []
        for k, q in plan['compare_queries'].items():
            w = q['rule_window'][0]
            if any(pno == w['page'] and overlaps(s, e, w['start'], w['end']) for pno, s, e in hits):
                single_cmp_windows.append(k)
        for sw in plan['skipped_multipage_rule_windows']:
            for pno, s, e in hits:
                for wp, ws, we in zip(sw['pages'], sw['starts'], sw['ends']):
                    if pno == wp and overlaps(s, e, ws, we):
                        skipped_multi_windows.append(sw['input'])

        # Which rule extraction sites overlap the anchor?
        matched_sites = []
        for sid, site in enumerate(grd_rev['rule']['sites']):
            a = site['action']
            if any(pno == a['page'] and overlaps(s, e, a['start'], a['end']) for pno, s, e in hits):
                matched_sites.append(sid)
        # Also look for wider matches: findings whose rule quote overlaps the anchor (even if action link missed!).
        quote_matched_findings = []
        for idx, f in enumerate(grd_rev['findings']):
            rq = f['quotes'].get('rule')
            if rq and any(pno == rq['page'] and overlaps(s, e, rq['start'], rq['end']) for pno, s, e in hits):
                quote_matched_findings.append(idx)

        # Shortlist policy page recall for this obligation's single-page compare windows.
        shortlist_pages = sorted({
            p['page'] for k in single_cmp_windows for p in plan['compare_queries'][k]['policy_shortlist']
        })
        policy_page_hit = (
            any(p in shortlist_pages for p in o['policy_pages'])
            if o['policy_pages'] else None
        )

        # Also check raw JSON compare outputs for this window even if quote verification failed.
        raw_cmp_items = []
        for k in single_cmp_windows:
            row = rows_by_input.get(k)
            if row:
                try:
                    parsed = json.loads(row['raw'])
                    for it in parsed.get('findings', []):
                        raw_cmp_items.append(dict(
                            input=k,
                            status=it.get('status'),
                            rule_quote=it.get('rule_quote', '')[:160],
                            policy_quote=it.get('policy_quote', '')[:160],
                            reason=it.get('reason', '')[:160],
                            draft=it.get('draft', '')[:160],
                        ))
                except Exception:
                    raw_cmp_items.append(dict(input=k, parse_error=True))

        obligations_trace.append({
            'id': o['id'],
            'rule_clause': o['rule_clause'],
            'rule_pages': o['rule_pages'],
            'spans_pages': o['spans_pages'],
            'expected_engine_status': o['expected_engine_status'],
            'policy_pages': o['policy_pages'],
            'anchor_hits': hits,
            'single_cmp_window_count': len(single_cmp_windows),
            'skipped_multi_window_count': len(skipped_multi_windows),
            'shortlist_policy_pages': shortlist_pages,
            'policy_page_in_shortlist': policy_page_hit,
            'matched_extraction_sites': matched_sites,
            'site_disagreements': [grd_rev['rule']['sites'][s]['disagreement'] for s in matched_sites],
            'quote_matched_finding_ids': quote_matched_findings,
            'linked_findings': [
                {
                    'id': idx,
                    'proposed': grd_rev['findings'][idx]['proposed'],
                    'unguarded_status': raw_rev['findings'][idx]['status'],
                    'guarded_status': grd_rev['findings'][idx]['status'],
                    'flags': grd_rev['findings'][idx]['flags'],
                    'policy_page': (grd_rev['findings'][idx]['quotes']['policy'] or {}).get('page'),
                    'draft': grd_rev['findings'][idx]['draft'][:200],
                    'reason': grd_rev['findings'][idx]['reason'][:200],
                }
                for idx in sorted({i for s in matched_sites for i, _ in grd_by_site.get(s, [])} | set(quote_matched_findings))
            ],
            'raw_compare_items_count': len(raw_cmp_items),
        })

    # Compact dump of all compare findings with status != None for manual review.
    all_findings_summary = [
        {
            'id': i,
            'page': f['page'],
            'proposed': f['proposed'],
            'unguarded_status': raw_rev['findings'][i]['status'],
            'guarded_status': f['status'],
            'flags': f['flags'],
            'rule_quote': (f['quotes']['rule'] or {}).get('text', '')[:180],
            'policy_page': (f['quotes']['policy'] or {}).get('page'),
            'policy_quote': (f['quotes']['policy'] or {}).get('text', '')[:180],
            'reason': f['reason'][:180],
            'draft': f['draft'][:180],
        }
        for i, f in enumerate(grd_rev['findings'])
    ]

    out = {
        'timing': timing,
        'done_reasons': dict(done_reasons),
        'done_reasons_by_stage': {k: dict(v) for k, v in stage_reasons.items()},
        'ingestion_artifacts': artifacts,
        'extraction': {
            'rule': summarize_extraction('rule', grd_rev['rule']),
            'policy': summarize_extraction('policy', grd_rev['policy']),
        },
        'unguarded_stats': stats(raw_rev),
        'guarded_stats': stats(grd_rev),
        'obligations_trace': obligations_trace,
        'all_findings': all_findings_summary,
    }
    (DATA / 'analysis.json').write_text(json.dumps(out, indent=2), encoding='utf8')
    print('=== TIMING ===')
    print(json.dumps(timing, indent=2))
    print('=== DONE REASONS ===', dict(done_reasons), {k: dict(v) for k, v in stage_reasons.items()})
    print('=== EXTRACTION RULE ===', json.dumps(out['extraction']['rule']))
    print('=== EXTRACTION POLICY ===', json.dumps(out['extraction']['policy']))
    print('=== UNGUARDED STATS ===', json.dumps(out['unguarded_stats'], indent=2))
    print('=== GUARDED STATS ===', json.dumps(out['guarded_stats'], indent=2))
    print('=== OBLIGATION TRACE SUMMARY ===')
    for t in obligations_trace:
        statuses = [(x['proposed'], x['guarded_status'], x['policy_page']) for x in t['linked_findings']]
        print(
            f"{t['id']} ({t['rule_clause']}, p{t['rule_pages']}, exp={t['expected_engine_status']}): "
            f"cmpW={t['single_cmp_window_count']} skipMW={t['skipped_multi_window_count']} "
            f"sites={t['matched_extraction_sites']} dis={t['site_disagreements']} "
            f"polHit={t['policy_page_in_shortlist']} polShort={t['shortlist_policy_pages']} "
            f"found={statuses}"
        )


if __name__ == '__main__':
    main()
