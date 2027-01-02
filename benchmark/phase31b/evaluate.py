"""Phase 31B — Reconstruct all 8 Phase 31A PDFs, build local visual inspector, and evaluate strictly."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import time

import pymupdf

from benchmark.phase31b.reconstruct import OUT, reconstruct_pdf
from benchmark.phase31b.viewer import build_viewer

DOCS = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs')
HERE = Path(__file__).resolve().parent
DATA = HERE.parent.parent / 'data' / 'phase31b'

PDFS = [
    ('pair1_rule', '0ed790586208.pdf', 'unseen'),
    ('pair1_policy', '6132acb3ef34.pdf', 'unseen'),
    ('pair2_rule', '8ed427e18c04.pdf', 'unseen'),
    ('pair2_policy', '048d4ab70e8f.pdf', 'unseen'),
    ('pair3_rule', '198461dac1f0.pdf', 'seen'),
    ('pair3_policy', 'a237106721d1.pdf', 'unseen'),
    ('scan_pure', '8a36b5164927.pdf', 'unseen_scanned'),
    ('scan_hybrid', '958e1a7a4199.pdf', 'unseen_hybrid'),
]


def tokens(s: str):
    return re.findall(r'[a-z0-9]{2,}', s.casefold())


def levenshtein(a, b):
    """Memory-efficient Levenshtein edit distance."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


def clean_ocr_eval(s: str) -> str:
    s = s.replace('\u2013', '-').replace('\u2014', '-').replace('\u201c', '"').replace('\u201d', '"').replace('\u2019', "'")
    return re.sub(r'\s+', ' ', s).strip()


def score_ocr_sample(rec, sample):
    pno = sample['page']
    page_text = ' '.join(n['text'] for n in rec['nodes'] if pno in n['pages'])
    ref = clean_ocr_eval(sample['reference_text'])
    hyp_full = clean_ocr_eval(page_text)
    # Locate the matching span inside page_text for fair local CER/WER comparison.
    ref_words = ref.split()
    hyp_words = hyp_full.split()
    # Anchor via first 3 words + last 3 words to slice corresponding region.
    start_idx = 0
    for i in range(max(0, len(hyp_words) - 2)):
        if hyp_words[i].strip('.,:;').casefold() == ref_words[0].strip('.,:;').casefold() and (
            i + 1 < len(hyp_words) and hyp_words[i + 1].strip('.,:;').casefold() == ref_words[1].strip('.,:;').casefold()
        ):
            start_idx = i
            break
    sliced = ' '.join(hyp_words[start_idx:start_idx + len(ref_words)])
    cer = levenshtein(ref, sliced) / max(1, len(ref))
    wer = levenshtein(ref.split(), sliced.split()) / max(1, len(ref.split()))
    return {
        'doc_key': sample['doc_key'],
        'page': pno,
        'region': sample['region'],
        'ref_chars': len(ref),
        'ref_words': len(ref_words),
        'cer': round(cer, 4),
        'wer': round(wer, 4),
        'matched_prefix': sliced[:100],
    }


def get_rss_mb():
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ('cb', wintypes.DWORD),
                ('PageFaultCount', wintypes.DWORD),
                ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t),
                ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t),
            ]

        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        h = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / (1024 * 1024), 1), round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:
        pass
    return None, None


def evaluate_one(rec, pdf_path: Path, seen_status: str):
    doc = pymupdf.open(pdf_path)
    # Build multiset of unique native body tokens across non-OCR pages (to keep coverage strictly <= 1.0!).
    native_pages = {pm['page'] for pm in rec['pages_meta'] if not pm['ocr_needed']}
    raw_tok_counts = Counter()
    for pno in native_pages:
        t = doc[pno - 1].get_text('text') or ''
        raw_tok_counts.update(tokens(t))
    doc.close()

    recon_tok_counts = Counter()
    for n in rec['nodes']:
        if any(p in native_pages for p in n['pages']):
            recon_tok_counts.update(tokens(n['text']))

    # Unique content coverage STRICTLY in [0.0, 1.0]: min(raw, recon) / raw!
    total_raw = sum(raw_tok_counts.values())
    if total_raw > 0:
        covered = sum(min(cnt, recon_tok_counts.get(tok, 0)) for tok, cnt in raw_tok_counts.items())
        missing = sum(max(0, cnt - recon_tok_counts.get(tok, 0)) for tok, cnt in raw_tok_counts.items())
        extra_or_dup_tokens = sum(max(0, cnt - raw_tok_counts.get(tok, 0)) for tok, cnt in recon_tok_counts.items())
        unique_cov = round(min(1.0, covered / total_raw), 4)
        missing_ratio = round(missing / total_raw, 4)
    else:
        covered = missing = extra_or_dup_tokens = 0
        unique_cov = None  # pure scanned: native denominator is 0 — measured by OCR CER/WER instead!
        missing_ratio = None

    # Duplicate nodes check (excluding suppressed metadata header tables!).
    seen_body = Counter(
        re.sub(r'[^a-z0-9]+', '', n['text'].casefold())[:80]
        for n in rec['nodes']
        if len(re.sub(r'[^a-z0-9]+', '', n['text'].casefold())) >= 60 and not n.get('is_metadata_header')
    )
    dup_body_nodes = sum(v - 1 for v in seen_body.values() if v > 1)

    # Reading order sanity: monotonically non-decreasing page numbers across nodes.
    node_pages = [n['pages'][0] for n in rec['nodes']]
    page_order_inversions = sum(1 for a, b in zip(node_pages, node_pages[1:]) if b < a)

    # Check table structural health.
    tables = [n for n in rec['nodes'] if n['kind'] == 'table']
    well_formed_tables = sum(1 for t in tables if (t.get('nrows') or 0) >= 2 and (t.get('ncols') or 0) >= 2)
    substantive_tables = sum(1 for t in tables if not t.get('is_metadata_header'))

    # Check reference integrity.
    graph_path = OUT / f"{rec['doc_key']}-{rec['sha256'][:12]}" / 'graph.json'
    graph = json.loads(graph_path.read_text(encoding='utf8'))
    node_ids = {n['id'] for n in graph['nodes']}
    dangling = sum(1 for e in graph['edges'] if e['from'] not in node_ids or e['to'] not in node_ids)
    ref_edges = [e for e in graph['edges'] if e['type'] == 'REFERENCES']
    unres = graph.get('unresolved_references', [])
    unres_by_reason = dict(Counter(u['reason'] for u in unres))

    return {
        'doc_key': rec['doc_key'],
        'file': rec['file'],
        'sha256_12': rec['sha256'][:12],
        'seen_status': seen_status,
        'pages': rec['pages'],
        'native_pages_count': len(native_pages),
        'ocr_needed_pages_count': len(rec['ocr_needed_pages']),
        'ocr_ran_pages_count': len(rec['ocr_ran_pages']),
        'unreadable_pages_count': len(rec['unreadable_pages']),
        'uncertain_regions_count': len(rec['uncertain_regions']),
        'unique_native_content_coverage': unique_cov,
        'missing_native_tokens': missing,
        'missing_native_ratio': missing_ratio,
        'extra_or_dup_tokens': extra_or_dup_tokens,
        'dup_body_nodes': dup_body_nodes,
        'suppressed_metadata_tables': len(rec['suppressed_metadata_tables']),
        'suppressed_margin_lines': rec['suppressed_margin_lines_count'],
        'node_counts': rec['node_counts'],
        'edge_counts': rec['edge_counts'],
        'tables_total': len(tables),
        'tables_substantive': substantive_tables,
        'tables_well_formed': well_formed_tables,
        'footnotes_count': rec['node_counts'].get('footnote', 0),
        'cross_page_continues': rec['edge_counts'].get('CONTINUES_ON', 0),
        'ref_resolved_count': len(ref_edges),
        'ref_unresolved_count': len(unres),
        'ref_unresolved_by_reason': unres_by_reason,
        'dangling_edges': dangling,
        'page_order_inversions': page_order_inversions,
        'total_spans': rec['total_spans'],
        'elapsed_seconds': rec['elapsed_seconds'],
        'ocr_seconds': rec['ocr_seconds'],
        'ref_sample': [f"{e['ref_text']} -> {e['to']}" for e in ref_edges[:6]],
    }


def main():
    t0 = time.perf_counter()
    records = []
    pdf_map = {}
    metrics = []
    for dk, fn, seen in PDFS:
        p = DOCS / fn
        pdf_map[dk] = p
        print(f'RECONSTRUCT {dk} ({fn}) ...', flush=True)
        rec = reconstruct_pdf(p, doc_key=dk, enable_ocr=True, out_dir=OUT)
        records.append(rec)
        m = evaluate_one(rec, p, seen)
        metrics.append(m)
        print(
            f"  cov={m['unique_native_content_coverage']} miss={m['missing_native_tokens']} "
            f"dupN={m['dup_body_nodes']} supMeta={m['suppressed_metadata_tables']} "
            f"ocr={m['ocr_ran_pages_count']}/{m['ocr_needed_pages_count']} unc={m['uncertain_regions_count']} "
            f"tbl={m['tables_substantive']}/{m['tables_total']} fn={m['footnotes_count']} "
            f"xp={m['cross_page_continues']} ref={m['ref_resolved_count']} unres={m['ref_unresolved_count']} "
            f"t={m['elapsed_seconds']}s (ocr={m['ocr_seconds']}s)",
            flush=True,
        )

    # OCR ground-truth accuracy against independent visual transcriptions
    gt = json.loads((HERE / 'ocr_ground_truth.json').read_text(encoding='utf8'))
    rec_by_key = {r['doc_key']: r for r in records}
    ocr_scores = [score_ocr_sample(rec_by_key[s['doc_key']], s) for s in gt['samples']]
    print('\n=== OCR ACCURACY (INDEPENDENT VISUAL TRANSCRIPTIONS) ===', flush=True)
    for osr in ocr_scores:
        print(' ', osr, flush=True)

    # Build local side-by-side HTML visual inspection report
    viewer_path = build_viewer(records, pdf_map)
    ws_mb, peak_mb = get_rss_mb()

    out = {
        'phase': '31b_reconstruction_foundation',
        'total_wall_seconds': round(time.perf_counter() - t0, 2),
        'rss_mb': ws_mb,
        'peak_rss_mb': peak_mb,
        'ocr_engine': next((r['ocr_engine'] for r in records if r['ocr_engine']), None),
        'documents': metrics,
        'ocr_ground_truth_scores': ocr_scores,
        'viewer_html': str(viewer_path),
    }
    (HERE / 'results.json').write_text(json.dumps(out, indent=2), encoding='utf8')
    print(f'\nDONE wall={out["total_wall_seconds"]}s peak_rss={peak_mb}MB viewer={viewer_path}', flush=True)


if __name__ == '__main__':
    main()
