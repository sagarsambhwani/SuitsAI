"""Phase 31C — Blind validation runner using the UNCHANGED Phase 31B parser & viewer."""
from collections import Counter
import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
from pathlib import Path
import re
import time

import pymupdf

import benchmark.phase31b.viewer as viewer_mod
from benchmark.phase31b.reconstruct import reconstruct_pdf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DOCS = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs')
DATA = ROOT / 'data' / 'phase31c'
ART_DIR = DATA / 'artifacts'
VIEWER_DIR = DATA / 'viewer'
PNG_DIR = DATA / 'sample_pngs'

LEGAL_PATTERNS = {
    'amounts_currencies': re.compile(r'(?:₹|rs\.?\s*|inr\s*)\d[\d,]*(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:crores?|lakhs?|lacs?|millions?|billions?)\b', re.I),
    'percentages_decimals': re.compile(r'\b\d+(?:\.\d+)?%|\b\d+\.\d+\b'),
    'deadlines_time_units': re.compile(r'\b\d+\s*(?:calendar|working|business)?\s*(?:days?|hours?|weeks?|months?|years?)\b', re.I),
    'dates': re.compile(r'\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2},?\s+\d{4}\b|\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?),?\s+\d{4}\b', re.I),
    'negations': re.compile(r'\b(?:shall not|must not|may not|no longer|cannot|never|neither|nor|prohibited|forbidden|not permitted)\b', re.I),
    'exceptions_conditions': re.compile(r'\b(?:except|unless|provided that|subject to|notwithstanding|excluding|save as)\b', re.I),
}


def get_peak_rss_mb():
    """Windows peak working set via kernel32.K32GetProcessMemoryInfo."""
    try:
        class PMC(ctypes.Structure):
            _fields_ = [
                ('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t),
            ]
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / 1048576, 1), round(pmc.PeakWorkingSetSize / 1048576, 1)
    except Exception:
        pass
    return None, None


def tokens(s):
    return re.findall(r'[a-z0-9]{2,}', s.casefold())


def norm_match(s):
    return re.sub(r'\s+', ' ', s.replace(',', '').replace('–', '-').replace('—', '-').replace('\xa0', ' ')).casefold().strip()


def legal_token_audit(native_raw_text, recon_native_text):
    out = {}
    for cls, rx in LEGAL_PATTERNS.items():
        raw_c = Counter(norm_match(m.group(0)) for m in rx.finditer(native_raw_text))
        rec_c = Counter(norm_match(m.group(0)) for m in rx.finditer(recon_native_text))
        tot = sum(raw_c.values())
        if tot == 0:
            out[cls] = {'raw': 0, 'kept': 0, 'missed': 0, 'rate': None, 'missed_samples': []}
            continue
        kept = sum(min(v, rec_c.get(k, 0)) for k, v in raw_c.items())
        missed_items = [(k, v - rec_c.get(k, 0)) for k, v in raw_c.items() if rec_c.get(k, 0) < v]
        out[cls] = {
            'raw': tot, 'kept': kept, 'missed': tot - kept,
            'rate': round(kept / tot, 4),
            'missed_samples': missed_items[:5],
        }
    return out


def parity_and_provenance_audit(rec, doc_dir: Path):
    md_text = (doc_dir / 'document.md').read_text(encoding='utf8')
    graph = json.loads((doc_dir / 'graph.json').read_text(encoding='utf8'))
    page_dims = {pm['page']: (pm['width'], pm['height']) for pm in rec['pages_meta']}

    missing_in_md = []
    bad_table_in_md = []
    for n in rec['nodes']:
        if f"[{n['id']}]" not in md_text:
            missing_in_md.append(n['id'])
        if n['kind'] == 'table' and n.get('headers'):
            first_hdr = re.sub(r'\s+', ' ', (n['headers'][0] or '')).strip()
            if first_hdr and first_hdr[:25].replace('|', '\\|') not in md_text:
                bad_table_in_md.append(n['id'])

    # Provenance check: every node & span maps to valid page 1..N and valid bbox inside page bounds
    bad_page_nodes = 0
    bad_bbox_nodes = 0
    missing_bbox_nodes = 0
    total_spans = 0
    bad_page_spans = 0
    for n in rec['nodes']:
        if not n['pages'] or any(not (1 <= p <= rec['pages']) for p in n['pages']):
            bad_page_nodes += 1
        bb = n.get('bbox')
        if not bb or len(bb) != 4:
            missing_bbox_nodes += 1
        else:
            pw, ph = page_dims[n['pages'][0]]
            x0, y0, x1, y1 = bb
            if x1 < x0 or y1 < y0 or x0 < -5 or y0 < -5 or x1 > pw + 10 or y1 > ph + 10:
                bad_bbox_nodes += 1
        for sp in n['spans']:
            total_spans += 1
            if not sp['pages'] or any(not (1 <= p <= rec['pages']) for p in sp['pages']):
                bad_page_spans += 1

    g_ids = {n['id'] for n in graph['nodes']}
    dangling = sum(1 for e in graph['edges'] if e['from'] not in g_ids or e['to'] not in g_ids)
    return {
        'nodes_total': len(rec['nodes']),
        'nodes_missing_in_md': len(missing_in_md),
        'tables_header_missing_in_md': len(bad_table_in_md),
        'spans_total': total_spans,
        'bad_page_nodes': bad_page_nodes,
        'missing_bbox_nodes': missing_bbox_nodes,
        'out_of_bounds_bbox_nodes': bad_bbox_nodes,
        'bad_page_spans': bad_page_spans,
        'dangling_graph_edges': dangling,
        'parity_ok': len(missing_in_md) == 0 and len(bad_table_in_md) == 0,
        'provenance_ok': bad_page_nodes == 0 and missing_bbox_nodes == 0 and bad_bbox_nodes == 0 and bad_page_spans == 0,
    }


def main():
    sel_raw = (HERE / 'SELECTION.json').read_bytes()
    sel_sha = sha256(sel_raw).hexdigest()
    sel = json.loads(sel_raw.decode('utf8'))
    print(f'SELECTION_SHA256={sel_sha} docs={len(sel["documents"])}', flush=True)

    ART_DIR.mkdir(parents=True, exist_ok=True)
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    records = []
    pdf_map = {}
    doc_reports = []

    for item in sel['documents']:
        dk, fn, stratum = item['doc_key'], item['file'], item['stratum']
        pdf_path = DOCS / fn
        pdf_map[dk] = pdf_path
        print(f'BLIND {dk} ({fn}, {item["pages"]}p, {stratum}) ...', flush=True)
        rec = reconstruct_pdf(pdf_path, doc_key=dk, enable_ocr=True, out_dir=ART_DIR)
        records.append(rec)
        doc_dir = ART_DIR / f'{dk}-{rec["sha256"][:12]}'

        # Native text coverage INCLUDING vs EXCLUDING documented metadata/margin suppression!
        pdf = pymupdf.open(pdf_path)
        native_pages = {pm['page'] for pm in rec['pages_meta'] if not pm['ocr_needed']}
        raw_native_text = '\n'.join(pdf[p - 1].get_text('text') or '' for p in sorted(native_pages))
        raw_c = Counter(tokens(raw_native_text))
        # Build suppressed-token multiset from canonical.json's documented suppression lists!
        sup_c = Counter()
        for sm in rec.get('suppressed_metadata_tables', []):
            sup_c.update(tokens(sm.get('preview', '')))
        sup_c_raw_tot = sum(raw_c.values())
        recon_native_text = '\n'.join(n['text'] for n in rec['nodes'] if any(p in native_pages for p in n['pages']))
        rec_c = Counter(tokens(recon_native_text))
        # Also compute coverage excluding repeating margin lines/page nums detected by >=3 pages.
        adj_raw = Counter(raw_c)
        for pno in sorted(native_pages):
            ph = pdf[pno - 1].rect.height
            for b in pdf[pno - 1].get_text('blocks'):
                if b[6] != 0:
                    continue
                if b[3] < ph * 0.12 or b[1] > ph * 0.88:
                    for ln in b[4].splitlines():
                        fl = re.sub(r'\s+', ' ', ln).strip()
                        if re.fullmatch(r'(?:page\s+\d+\s*(?:of|/)\s*\d+|\d{1,4}\s*[|/]\s*\d{1,4}|\d{1,4})', fl, re.I):
                            for tok in tokens(fl):
                                if adj_raw[tok] > 0:
                                    adj_raw[tok] -= 1
        # Subtract exact suppressed-margin-line tokens (only lines flagged in margin bands repeating >=3 pages).
        rep_margin = Counter()
        for pno in sorted(native_pages):
            ph = pdf[pno - 1].rect.height
            seen_pg = set()
            for b in pdf[pno - 1].get_text('blocks'):
                if b[6] == 0 and (b[3] < ph * 0.11 or b[1] > ph * 0.89):
                    for ln in b[4].splitlines():
                        fl = re.sub(r'\s+', ' ', ln).strip()
                        if fl and fl not in seen_pg:
                            rep_pg = fl
                            rep_margin[rep_pg] += 1
                            seen_pg.add(rep_pg)
        rep_set = {k for k, v in rep_margin.items() if v >= 3}
        for pno in sorted(native_pages):
            ph = pdf[pno - 1].rect.height
            for b in pdf[pno - 1].get_text('blocks'):
                if b[6] == 0 and (b[3] < ph * 0.11 or b[1] > ph * 0.89):
                    for ln in b[4].splitlines():
                        fl = re.sub(r'\s+', ' ', ln).strip()
                        if fl in rep_set:
                            for tok in tokens(fl):
                                if adj_raw[tok] > 0:
                                    adj_raw[tok] -= 1
        # Subtract suppressed metadata table tokens (exact repeating header tables from doc pages)
        for sm in rec.get('suppressed_metadata_tables', []):
            x0, y0, x1, y1 = sm['bbox']
            r = pymupdf.Rect(x0, y0, x1, y1)
            txt = pdf[sm['page'] - 1].get_text('text', clip=r) or ''
            for tok in tokens(txt):
                if adj_raw[tok] > 0:
                    adj_raw[tok] -= 1

        if sum(adj_raw.values()) > 0:
            cov_adj = round(min(1.0, sum(min(v, rec_c.get(k, 0)) for k, v in adj_raw.items()) / sum(adj_raw.values())), 4)
            miss_adj = sum(max(0, v - rec_c.get(k, 0)) for k, v in adj_raw.items())
            cov_raw = round(min(1.0, sum(min(v, rec_c.get(k, 0)) for k, v in raw_c.items()) / sup_c_raw_tot), 4)
            miss_tok_samples = [(k, v - rec_c.get(k, 0)) for k, v in adj_raw.items() if rec_c.get(k, 0) < v]
            miss_tok_samples.sort(key=lambda x: -x[1])
            legal_audit = legal_token_audit(raw_native_text, recon_native_text)
        else:
            cov_adj = cov_raw = None
            miss_adj = 0
            miss_tok_samples = []
            legal_audit = {}

        # Save 150 DPI PNG sample for first OCR page (if any) for independent visual transcription!
        ocr_sample_png = None
        if rec['ocr_ran_pages']:
            pno = rec['ocr_ran_pages'][0]
            pix = pdf[pno - 1].get_pixmap(dpi=150, alpha=False)
            ocr_sample_png = f'{dk}_p{pno}.png'
            pix.save(str(PNG_DIR / ocr_sample_png))
        pdf.close()

        # Duplicate substantive body nodes (excl. metadata headers)
        seen_body = Counter(
            re.sub(r'[^a-z0-9]+', '', n['text'].casefold())[:80]
            for n in rec['nodes']
            if len(re.sub(r'[^a-z0-9]+', '', n['text'].casefold())) >= 60 and not n.get('is_metadata_header')
        )
        dup_body = sum(v - 1 for v in seen_body.values() if v > 1)
        node_pages = [n['pages'][0] for n in rec['nodes']]
        inversions = sum(1 for a, b in zip(node_pages, node_pages[1:]) if b < a)
        tables = [n for n in rec['nodes'] if n['kind'] == 'table']
        subst_tbls = [t for t in tables if not t.get('is_metadata_header')]
        bad_tbls = sum(1 for t in tables if (t.get('nrows') or 0) < 2 or (t.get('ncols') or 0) < 2)
        pp_audit = parity_and_provenance_audit(rec, doc_dir)

        graph = json.loads((doc_dir / 'graph.json').read_text(encoding='utf8'))
        ref_edges = [e for e in graph['edges'] if e['type'] == 'REFERENCES']
        unres = graph.get('unresolved_references', [])

        rep = {
            'doc_key': dk, 'file': fn, 'stratum': stratum, 'pages': rec['pages'],
            'native_pages': len(native_pages),
            'ocr_needed': len(rec['ocr_needed_pages']),
            'ocr_ran': len(rec['ocr_ran_pages']),
            'ocr_sample_png': ocr_sample_png,
            'unreadable_pages': len(rec['unreadable_pages']),
            'uncertain_regions': len(rec['uncertain_regions']),
            'cov_raw_native': cov_raw,
            'cov_excl_metadata': cov_adj,
            'missing_substantive_tokens': miss_adj,
            'missing_token_samples': miss_tok_samples[:10],
            'dup_body_nodes': dup_body,
            'suppressed_metadata_tables': len(rec['suppressed_metadata_tables']),
            'suppressed_margin_lines': rec['suppressed_margin_lines_count'],
            'node_counts': rec['node_counts'],
            'edge_counts': rec['edge_counts'],
            'tables_substantive': len(subst_tbls),
            'tables_total': len(tables),
            'tables_malformed': bad_tbls,
            'footnotes': rec['node_counts'].get('footnote', 0),
            'cross_page_continues': rec['edge_counts'].get('CONTINUES_ON', 0),
            'ref_resolved': len(ref_edges),
            'ref_unresolved': len(unres),
            'ref_unresolved_by_reason': dict(Counter(u['reason'] for u in unres)),
            'ref_samples': [{'ref': e['ref_text'], 'to': e['to'], 'from': e['from']} for e in ref_edges[:10]],
            'page_order_inversions': inversions,
            'parity_and_provenance': pp_audit,
            'legal_tokens': legal_audit,
            'elapsed_seconds': rec['elapsed_seconds'],
            'ocr_seconds': rec['ocr_seconds'],
        }
        doc_reports.append(rep)
        print(
            f"  covAdj={cov_adj} (raw={cov_raw}) miss={miss_adj} dupN={dup_body} supM={rep['suppressed_metadata_tables']} "
            f"ocr={rep['ocr_ran']}/{rep['ocr_needed']} unc={rep['uncertain_regions']} tbl={len(subst_tbls)}/{len(tables)} "
            f"fn={rep['footnotes']} xp={rep['cross_page_continues']} ref={len(ref_edges)}/{len(unres)} "
            f"par={pp_audit['parity_ok']} prov={pp_audit['provenance_ok']} t={rec['elapsed_seconds']}s",
            flush=True,
        )

    # Build combined local HTML visual inspection viewer using UNCHANGED Phase 31B viewer!
    viewer_mod.OUT = VIEWER_DIR
    viewer_path = viewer_mod.build_viewer(records, pdf_map)
    ws_mb, peak_mb = get_peak_rss_mb()

    out = {
        'phase': '31c_blind_validation',
        'selection_sha256': sel_sha,
        'engine_commit': '0684244e3b7e4f7b1d515171be483b9abf7eac4a',
        'engine_modified': False,
        'total_wall_seconds': round(time.perf_counter() - t0, 2),
        'rss_mb': ws_mb,
        'peak_rss_mb': peak_mb,
        'viewer_html': str(viewer_path),
        'documents': doc_reports,
    }
    (DATA / 'blind_raw_results.json').write_text(json.dumps(out, indent=2), encoding='utf8')
    print(f'\nBLIND_DONE wall={out["total_wall_seconds"]}s ws={ws_mb}MB peak={peak_mb}MB viewer={viewer_path}', flush=True)


if __name__ == '__main__':
    main()
