"""Phase 31A — Independent LLM-free reconstruction audit across 8 real PDFs (3 pairs + 2 scanned/difficult)."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import re

import pymupdf

DOCS = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs')
OUT = Path('F:/NewWorkspace/VoyagerAI-31a/data/phase31a')
PROTO_RECON = Path('F:/NewWorkspace/VoyagerAI-31a/benchmark/phase31p/reconstruct.py')

PDFS = [
    ('pair1_rule', '0ed790586208.pdf', 'R', 'unseen', 'RBI DPSS Digital Payments Customer Protection 2026 (9p)'),
    ('pair1_policy', '6132acb3ef34.pdf', 'P', 'unseen', 'Nainital Bank Customer Compensation Policy v1.4 (15p)'),
    ('pair2_rule', '8ed427e18c04.pdf', 'R', 'unseen', 'RBI DOR Commercial Banks Governance 2nd Amendment 2026 (13p)'),
    ('pair2_policy', '048d4ab70e8f.pdf', 'P', 'unseen', 'Union Bank Disclosure Policy 2025-26 (69p)'),
    ('pair3_rule', '198461dac1f0.pdf', 'R', 'seen', 'RBI DOR EBT Liability 3rd Amendment 2026 (14p)'),
    ('pair3_policy', 'a237106721d1.pdf', 'P', 'unseen', 'Nainital Bank Customer Protection Policy 2026 (14p)'),
    ('scan_pure', '8a36b5164927.pdf', 'S', 'unseen_difficult', 'Compensation Policy 2023-24 PURE SCANNED (18p)'),
    ('scan_hybrid', '958e1a7a4199.pdf', 'H', 'unseen_difficult', 'Materiality Policy HYBRID digital+scanned (43p)'),
]


def load_recon(module_path: Path, cache_dir: Path):
    spec = importlib.util.spec_from_file_location('recon_mod', module_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.OUT = cache_dir
    return mod


def norm_alnum(s):
    return re.sub(r'[^a-z0-9]+', '', s.casefold())


def audit_one(mod, tag, fname, prefix, seen_status, desc):
    path = DOCS / fname
    doc = pymupdf.open(path)
    raw_pages = [pg.get_text('text') or '' for pg in doc]
    raw_nonws = [len(re.sub(r'\s+', '', t)) for t in raw_pages]
    # True low-text / image-only pages (independent OCR ground-truth proxy)
    true_low_img_pages = [
        i + 1 for i, pg in enumerate(doc)
        if raw_nonws[i] < 80 and len(pg.get_images(full=True)) > 0
    ]
    # Independent footnote marker probe on raw bottom lines
    footnote_lines_raw = 0
    for t in raw_pages:
        lines = [l.strip() for l in t.splitlines() if l.strip()]
        for l in lines[-6:]:
            if re.match(r'^(?:\*+|\d{1,2}\s+(?:Please|Note|Refer|As per|With effect|Inserted|Substituted|Omitted|Subject|Effective))', l):
                footnote_lines_raw += 1

    # Multi-column heuristic: blocks sharing y-band with non-overlapping x ranges (non-table)
    multicol_pages = []
    for i, pg in enumerate(doc):
        pw = pg.rect.width
        left_b = right_b = 0
        for b in pg.get_text('blocks'):
            if b[6] != 0 or not b[4].strip():
                continue
            w = b[2] - b[0]
            if w < pw * 0.42:
                if b[2] < pw * 0.52:
                    left_b += 1
                elif b[0] > pw * 0.48:
                    right_b += 1
        if left_b >= 4 and right_b >= 4:
            multicol_pages.append(i + 1)

    rec = mod.reconstruct_pdf(path, prefix)
    nodes = rec['nodes']
    edges = rec['edges']
    all_node_text = '\n'.join(n['text'] for n in nodes)
    recon_nonws = len(re.sub(r'\s+', '', all_node_text))
    total_raw_nonws = sum(raw_nonws)
    coverage_ratio = round(recon_nonws / total_raw_nonws, 4) if total_raw_nonws else 0.0

    # Check footnote survival in reconstructed node text
    fn_kept = 0
    for t in raw_pages:
        lines = [l.strip() for l in t.splitlines() if l.strip()]
        for l in lines[-6:]:
            if re.match(r'^(?:\*+|\d{1,2}\s+(?:Please|Note|Refer|As per|With effect|Inserted|Substituted|Omitted|Subject|Effective))', l):
                key = norm_alnum(l[:40])
                if key and key in norm_alnum(all_node_text):
                    fn_kept += 1

    # Check table health & suspicious captions (prose sentence captured as caption!)
    tables = [n for n in nodes if n['kind'] == 'table']
    bad_captions = [
        {'id': t['id'], 'label': t['label'], 'title': t['title'][:90]}
        for t in tables
        if len(t['title']) > 80 and any(w in t['title'].casefold() for w in ('and ', 'shall ', 'mandatory', 'annexure', 'chapter', 'following'))
    ]
    empty_cell_tables = 0
    for t in tables:
        rows = t.get('rows') or []
        cells = [c for r in rows for c in r]
        if cells and (sum(1 for c in cells if not c.strip()) / len(cells)) > 0.45:
            empty_cell_tables += 1

    # Check duplicate node text (e.g., table content duplicated in prose node)
    seen_txt = Counter(norm_alnum(n['text'])[:80] for n in nodes if len(norm_alnum(n['text'])) >= 60)
    dup_prefixes = sum(v - 1 for v in seen_txt.values() if v > 1)

    # Check reference graph integrity
    node_ids = {n['id'] for n in nodes}
    dangling_edges = sum(1 for e in edges if e['from'] not in node_ids or e['to'] not in node_ids)
    self_ref_edges = sum(1 for e in edges if e['type'] == 'REFERENCES' and e['from'] == e['to'])

    # Check OCR detection recall
    det_ocr = set(rec['ocr_needed_pages'])
    true_ocr = set(true_low_img_pages)
    ocr_missed = sorted(true_ocr - det_ocr)
    ocr_detected = sorted(true_ocr & det_ocr)

    # Sample headings & clause labels to judge numbering generalization
    clause_labels = [n['label'] for n in nodes if n['kind'] == 'clause' and n['label']]
    headings = [n['text'][:65] for n in nodes if n['kind'] == 'heading'][:6]

    doc.close()
    return {
        'tag': tag,
        'file': fname,
        'seen_status': seen_status,
        'description': desc,
        'pages': len(raw_pages),
        'raw_nonws': total_raw_nonws,
        'recon_nonws': recon_nonws,
        'text_coverage_ratio': coverage_ratio,
        'node_counts': rec['node_counts'],
        'edge_counts': rec['edge_counts'],
        'total_spans': rec['total_spans'],
        'clauses_detected': len(clause_labels),
        'sample_clause_labels': clause_labels[:12],
        'sample_headings': headings,
        'tables_found': len(tables),
        'empty_cell_tables_gt45pct': empty_cell_tables,
        'suspicious_prose_captions': bad_captions,
        'cross_page_stitched': len(rec['cross_page_nodes']),
        'cross_page_sample': [(x['label'], x['pages']) for x in rec['cross_page_nodes'][:5]],
        'footnotes_raw_probe': footnote_lines_raw,
        'footnotes_kept': fn_kept,
        'duplicate_text_nodes': dup_prefixes,
        'dangling_edges': dangling_edges,
        'self_ref_edges': self_ref_edges,
        'multicol_suspect_pages': multicol_pages[:10],
        'true_ocr_needed_pages_count': len(true_ocr),
        'detected_ocr_needed_pages_count': len(det_ocr),
        'ocr_missed_pages_count': len(ocr_missed),
        'ocr_engine_implemented': False,
    }


def main():
    import sys
    variant = sys.argv[1] if len(sys.argv) > 1 else 'baseline'
    recon_path = Path(sys.argv[2]) if len(sys.argv) > 2 else PROTO_RECON
    cache_dir = OUT / f'recon_{variant}'
    cache_dir.mkdir(parents=True, exist_ok=True)
    mod = load_recon(recon_path, cache_dir)
    results = [audit_one(mod, *spec) for spec in PDFS]
    out_file = OUT / f'reconstruction_audit_{variant}.json'
    out_file.write_text(json.dumps(results, indent=2), encoding='utf8')
    for r in results:
        print(
            f"{r['tag']:13s} ({r['file'][:8]}) p={r['pages']:2d} cov={r['text_coverage_ratio']:.3f} "
            f"cl={r['clauses_detected']:3d} tbl={r['tables_found']:2d} badCap={len(r['suspicious_prose_captions'])} "
            f"xp={r['cross_page_stitched']:2d} fn={r['footnotes_kept']}/{r['footnotes_raw_probe']} "
            f"dup={r['duplicate_text_nodes']:2d} ocr={r['detected_ocr_needed_pages_count']}/{r['true_ocr_needed_pages_count']} "
            f"ref={r['edge_counts'].get('REFERENCES',0):3d}"
        )
        if r['suspicious_prose_captions']:
            print('   badCap:', r['suspicious_prose_captions'][:2])
        if r['sample_clause_labels']:
            print('   labels:', r['sample_clause_labels'][:8])


if __name__ == '__main__':
    main()
