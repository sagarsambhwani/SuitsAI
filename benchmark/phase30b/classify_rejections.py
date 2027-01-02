"""Classify all 299 saved Phase 30 extraction rejections (read-only analysis)."""
from collections import Counter
import json
from pathlib import Path
import re

from benchmark.phase27b.audit import locate, norm
from benchmark.phase27c.pipeline import FIELDS, cite, decode, ingest, whole_words

P30_DATA = Path('F:/NewWorkspace/VoyagerAI-30/data/phase30')
OUT_DIR = Path('F:/NewWorkspace/VoyagerAI-30b/data/phase30b')
RULE_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
POLICY_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')

STOP = {'the', 'and', 'for', 'with', 'that', 'this', 'from', 'shall', 'will', 'are', 'not', 'any', 'all', 'its', 'her', 'his'}


def loose_norm(s):
    """Normalize punctuation, case, quotes, slash/hyphen spacing, and pypdf mid-word gaps."""
    s = s.replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u2010', '-').replace('\u2013', '-').replace('\u2014', '-')
    s = re.sub(r'\s*/\s*', '/', s)
    s = re.sub(r'\s*-\s*', '-', s)
    s = re.sub(r'[\.,;:]+$', '', s.strip())
    s = re.sub(r'\s+', ' ', s).casefold().strip()
    return s


def compact_alnum(s):
    return re.sub(r'[^a-z0-9]+', '', s.casefold())


def tokens(s):
    return [t for t in re.findall(r'[a-z0-9]{2,}', s.casefold()) if t not in STOP]


def classify_field(parts, value, source_pages, field_name):
    """Return (sub_cause, evidence_note)."""
    nv = norm(value)
    hits = []
    saw_dup = False
    saw_clip = False
    for part in parts:
        found = locate(part['text'], nv, part['page'])
        if found == 'duplicate':
            saw_dup = True
        elif not isinstance(found, str):
            if not whole_words(source_pages[found.page - 1], part['start'] + found.start, part['start'] + found.end):
                saw_clip = True
            hits.append(found)
    if saw_dup or len(hits) > 1:
        return 'ambiguous_match', 'matches >1 position in window'
    if saw_clip:
        return 'word_boundary_clip', 'verbatim substring clipped mid-word (whole_words failed)'

    # Formatting difference: punctuation/case/slash/hyphen/pypdf-space normalization
    lv = loose_norm(value)
    if lv and any(lv in loose_norm(p['text']) for p in parts):
        return 'formatting_difference', 'matches after case/quote/slash/hyphen/trailing-punct norm'
    # Also detect pypdf mid-word spacing splits (e.g. "EBT s", "t he", "M echanisms")
    cv = compact_alnum(value)
    if cv and len(cv) >= 4 and any(cv in compact_alnum(p['text']) for p in parts):
        return 'formatting_difference', 'matches after removing whitespace/punct (pypdf mid-word split or spacing)'
    # Cross-page join inside 2-page window
    if len(parts) > 1:
        joined_l = loose_norm(' '.join(p['text'] for p in parts))
        joined_c = compact_alnum(' '.join(p['text'] for p in parts))
        if (lv and lv in joined_l) or (cv and len(cv) >= 4 and cv in joined_c):
            return 'formatting_difference', 'spans joined 2-page boundary inside window'

    # Check if value appears verbatim elsewhere in the full document (outside window -> hallucinated context / wrong window)
    if cv and len(cv) >= 8 and any(cv in compact_alnum(pg) for pg in source_pages):
        return 'incorrect_actor_or_action_identification', 'phrase exists elsewhere in document, not in supplied window'

    # Paraphrase / non-contiguous splice vs genuine hallucination via content-token containment
    v_toks = tokens(value)
    win_toks = set(tokens(' '.join(p['text'] for p in parts)))
    if not v_toks:
        return 'genuine_hallucination', 'no content tokens'
    overlap = sum(1 for t in v_toks if t in win_toks) / len(v_toks)
    # Check if every token occurs in window but non-contiguously or reworded
    if overlap >= 0.75:
        return 'paraphrase', f'token_containment={overlap:.2f} (non-contiguous splice or light rewording)'
    if overlap >= 0.45:
        return 'paraphrase', f'token_containment={overlap:.2f} (moderate paraphrase)'
    # Special check for bare generic actor words invented (e.g., "bank", "customer", "RBI")
    return 'genuine_hallucination', f'token_containment={overlap:.2f} (mostly absent from window)'


def primary_bucket(field_causes):
    """Map an item's failing fields into one of the 5 requested mutually-exclusive buckets."""
    # Priority captures the most severe reason the item cannot be grounded as extracted:
    causes = {c for _, c, _ in field_causes}
    failing_fields = {f for f, _, _ in field_causes}
    if 'genuine_hallucination' in causes:
        return 'genuine_hallucination'
    if 'paraphrase' in causes:
        return 'paraphrase'
    if 'incorrect_actor_or_action_identification' in causes:
        return 'incorrect_actor_or_action_identification'
    if 'word_boundary_clip' in causes:
        return 'incorrect_actor_or_action_identification'
    if 'ambiguous_match' in causes:
        return 'ambiguous_match'
    if 'formatting_difference' in causes:
        return 'formatting_difference'
    return 'other'


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    plan = json.loads((P30_DATA / 'plan_meta.json').read_text(encoding='utf8'))
    rows = [json.loads(l) for l in (P30_DATA / '30-local.jsonl').read_bytes().splitlines()]
    rule_pages = [p.text for p in ingest(RULE_PDF.name, RULE_PDF.read_bytes()).read()]
    policy_pages = [p.text for p in ingest(POLICY_PDF.name, POLICY_PDF.read_bytes()).read()]

    summary = {}
    samples = {}

    for side, pages, win_map in (('rule', rule_pages, plan['rule_windows']), ('policy', policy_pages, plan['policy_windows'])):
        total_raw = 0
        accepted = 0
        rejected = 0
        item_buckets = Counter()
        item_buckets_by_cause_only = Counter()
        field_subcauses = Counter()
        field_by_name = {f: Counter() for f in FIELDS}
        actor_only_fails = 0
        action_only_fails = 0
        both_actor_action_fails = 0
        actor_fail_but_action_ok = 0
        side_samples = {}
        # Sub-check: how many rejected items would become accepted under loose_norm/compact_alnum (formatting fix alone)?
        recoverable_by_formatting_only = 0
        recoverable_by_formatting_excluding_dup_clip = 0
        # Sub-check: how many rejections come from actor field alone vs action field?
        non_empty_field_fails = Counter()

        for r in rows:
            if r['stage'] != side:
                continue
            parts = win_map[r['input']]
            data = json.loads(r['raw'])
            decoded = decode(parts, r, pages)
            assert decoded is not None and len(decoded) == len(data['duties'])
            for item, dec in zip(data['duties'], decoded, strict=True):
                total_raw += 1
                if dec is not None:
                    accepted += 1
                    continue
                rejected += 1
                # Identify every field that failed cite() (plus empty action!)
                field_causes = []
                if not item['action'].strip():
                    field_causes.append(('action', 'incorrect_actor_or_action_identification', 'empty action'))
                for f in FIELDS:
                    v = item[f]
                    if not v.strip():
                        continue
                    if cite(parts, v, pages) is None:
                        sub, note = classify_field(parts, v, pages, f)
                        field_causes.append((f, sub, note))
                        field_subcauses[sub] += 1
                        field_by_name[f][sub] += 1
                        non_empty_field_fails[f] += 1

                failing_names = {f for f, _, _ in field_causes}
                if failing_names == {'actor'}:
                    actor_only_fails += 1
                elif failing_names == {'action'}:
                    action_only_fails += 1
                elif 'actor' in failing_names and 'action' in failing_names:
                    both_actor_action_fails += 1
                if 'actor' in failing_names and 'action' not in failing_names:
                    actor_fail_but_action_ok += 1

                if all(sub == 'formatting_difference' for _, sub, _ in field_causes):
                    recoverable_by_formatting_only += 1
                    recoverable_by_formatting_excluding_dup_clip += 1

                bucket = primary_bucket(field_causes)
                item_buckets[bucket] += 1
                if len(side_samples.get(bucket, [])) < 3:
                    side_samples.setdefault(bucket, []).append({
                        'pages': [p['page'] for p in parts],
                        'failing_fields': [{'field': f, 'sub_cause': s, 'note': n, 'value': item[f][:120]} for f, s, n in field_causes],
                        'action': item['action'][:120],
                    })

        assert accepted + rejected == total_raw
        summary[side] = {
            'total_raw_items': total_raw,
            'accepted_items': accepted,
            'rejected_items': rejected,
            'item_buckets': dict(item_buckets),
            'field_subcauses_total': dict(field_subcauses),
            'field_failures_by_name': dict(non_empty_field_fails),
            'field_subcauses_by_name': {k: dict(v) for k, v in field_by_name.items()},
            'actor_only_failures': actor_only_fails,
            'action_only_failures': action_only_fails,
            'actor_and_action_failures': both_actor_action_fails,
            'actor_failed_while_action_valid': actor_fail_but_action_ok,
            'items_recoverable_by_formatting_norm_only': recoverable_by_formatting_only,
        }
        samples[side] = side_samples

    # Combined totals across both rule + policy (299 rejected items)
    combined_buckets = Counter(summary['rule']['item_buckets']) + Counter(summary['policy']['item_buckets'])
    combined_sub = Counter(summary['rule']['field_subcauses_total']) + Counter(summary['policy']['field_subcauses_total'])
    out = {
        'combined': {
            'total_raw_items': summary['rule']['total_raw_items'] + summary['policy']['total_raw_items'],
            'accepted_items': summary['rule']['accepted_items'] + summary['policy']['accepted_items'],
            'rejected_items': summary['rule']['rejected_items'] + summary['policy']['rejected_items'],
            'item_buckets': dict(combined_buckets),
            'field_subcauses_total': dict(combined_sub),
            'actor_failed_while_action_valid': summary['rule']['actor_failed_while_action_valid'] + summary['policy']['actor_failed_while_action_valid'],
            'actor_only_failures': summary['rule']['actor_only_failures'] + summary['policy']['actor_only_failures'],
            'action_only_failures': summary['rule']['action_only_failures'] + summary['policy']['action_only_failures'],
            'items_recoverable_by_formatting_norm_only': summary['rule']['items_recoverable_by_formatting_norm_only'] + summary['policy']['items_recoverable_by_formatting_norm_only'],
        },
        'by_side': summary,
        'samples': samples,
    }
    (OUT_DIR / 'rejection_classification.json').write_text(json.dumps(out, indent=2), encoding='utf8')
    print(json.dumps(out['combined'], indent=2))
    print('--- RULE ---')
    print(json.dumps(summary['rule'], indent=2))
    print('--- POLICY ---')
    print(json.dumps(summary['policy'], indent=2))


if __name__ == '__main__':
    main()
