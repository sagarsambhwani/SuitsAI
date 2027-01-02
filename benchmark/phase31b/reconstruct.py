"""Phase 31B — General-purpose deterministic PDF reconstruction + selective local RapidOCR.

Zero generative LLM calls. Zero document-specific rules.
Outputs 3 reusable artifacts per PDF (cached by SHA-256):
  1. canonical.json  — nodes, spans, dual original/normalized text, coords, OCR conf, provenance
  2. document.md     — derived human-readable hierarchical Markdown
  3. graph.json      — structural edges (CONTAINS, CONTINUES_ON, REFERENCES, HAS_FOOTNOTE) + unresolved_references
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import time

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'data' / 'phase31b' / 'artifacts'
OCR_LOW_CONF = 0.70
OCR_DPI = 150

# Strictly generic structural patterns (no bank names, circular codes, or doc-specific phrases).
RE_PAGE_NUM = re.compile(r'^(?:page\s+\d+\s*(?:of|/)\s*\d+|\d{1,4}\s*[|/]\s*\d{1,4}|\d{1,4})$', re.IGNORECASE)
RE_CLAUSE = re.compile(
    r'^(?:[\u201c"]\s*)?'
    r'(?P<num>\d{1,3}[A-Z]?\.(?:\d+\.)*\d*|\d{1,3}[A-Z]\.|\d{1,2}\.(?=\s+[A-Z])|\(\d{1,2}[a-z]?\)|\([a-z]\)|[ivx]{1,4}\))',
)
RE_SUBCLAUSE_SPLIT = re.compile(
    r'\n(?=(?:\(\d{1,2}[a-z]?\)|\([a-z]\)|\d{1,3}[A-Z]?(?:\.\d+)*\.\s|[ivx]{1,4}\)\s))'
)
RE_HEADING_PREFIX = re.compile(
    r'^(?:chapter|section|part|schedule|appendix|annexure|annex)\s*[–\-:]?\s*(?:[IVXLC]+|\d+|[A-Z])(?:\(\d+\))?\b',
    re.IGNORECASE,
)
RE_STANDALONE_TABLE_CAPTION = re.compile(
    r'^table\s*[-–:]?\s*(\d{1,2}[A-Z]?)\s*(?:[:.\-–]\s*.{0,90})?$',
    re.IGNORECASE,
)
RE_PROSE_NOT_CAPTION = re.compile(
    r'\b(?:of\s+annex(?:ure)?|as\s+per|refer(?:red)?|shall|must|mandatorily|mentioned\s+in|given\s+in|shown\s+in|set\s+out\s+in)\b',
    re.IGNORECASE,
)
RE_TABLE_NUM = re.compile(r'^table\s*[-–:]?\s*(\d{1,2}[A-Z]?)\b', re.IGNORECASE)
RE_FOOTNOTE_START = re.compile(
    r'^(?:[*†‡]+|\d{1,2}\s+(?:[A-Z][a-z]|http|www\.)|note\s*[:\-–]|source\s*[:\-–])',
    re.IGNORECASE,
)
RE_TERMINAL = re.compile(r'[.?!:;”"\)]\s*$')
RE_CONT_START = re.compile(
    r'^(?:[a-z(\[]|and\b|or\b|to\b|which\b|where\b|provided\b|however,|further,|accordingly,|in\s+case|explanation\s*:)',
    re.IGNORECASE,
)
# Exact, singular/enumerated reference patterns (avoids "Annexes" -> "Annex s").
RE_REF_TARGET = [
    ('paragraph', re.compile(r'\b(?:paragraphs?|paras?)\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b', re.IGNORECASE)),
    ('clause', re.compile(r'\b(?:clauses?|sections?)\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b', re.IGNORECASE)),
    ('table', re.compile(r'\btable\s*[-–]?\s*(\d{1,2}[A-Z]?)\b', re.IGNORECASE)),
    ('annex', re.compile(r'\b(?:annexure|annex)\s*[-–]?\s*([IVXLC]+(?:\(\d+\))?|\d{1,2}(?:\(\d+\))?|[A-Z](?![a-z]))\b', re.IGNORECASE)),
    ('appendix', re.compile(r'\bappendix\s*[-–]?\s*([IVXLC]+|\d{1,2}|[A-Z](?![a-z]))\b', re.IGNORECASE)),
    ('schedule', re.compile(r'\bschedule\s*[-–]?\s*([IVXLC]+|\d{1,2}|[A-Z](?![a-z]))\b', re.IGNORECASE)),
]


def normalize_text(s: str) -> str:
    s = s.replace('\uf0b7', '- ').replace('\u2022', '- ').replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    s = re.sub(r'([A-Za-z])-\s+([a-z])', r'\1-\2', s)
    return s.strip()


def norm_key(s: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', s.casefold())


def norm_label_exact(s: str) -> str:
    """Canonical exact label key (no substring matching!)."""
    s = s.replace('–', '-').replace('—', '-')
    s = re.sub(r'\s+', ' ', s).casefold().strip()
    s = re.sub(r'\s*-\s*', ' ', s)
    return s.rstrip('.:;,')


def bbox_overlaps(a, b, tol=2.0) -> bool:
    return not (a[2] <= b[0] + tol or a[0] >= b[2] - tol or a[3] <= b[1] + tol or a[1] >= b[3] - tol)


def table_signature(rows) -> str:
    flat = ' | '.join(re.sub(r'\s+', ' ', (c or '').strip()).casefold() for r in rows for c in r)
    return sha256(flat.encode('utf8')).hexdigest()[:16]


def table_to_md(rows) -> str:
    if not rows:
        return ''
    ncols = max(len(r) for r in rows)
    norm_rows = []
    for r in rows:
        cells = [re.sub(r'\s+', ' ', (c or '').replace('\uf0b7', '• ')).strip().replace('|', '\\|') for c in r]
        cells += [''] * (ncols - len(cells))
        norm_rows.append(cells)
    out = [
        '| ' + ' | '.join(norm_rows[0]) + ' |',
        '| ' + ' | '.join(['---'] * ncols) + ' |',
    ]
    for r in norm_rows[1:]:
        out.append('| ' + ' | '.join(r) + ' |')
    return '\n'.join(out)


def is_standalone_table_caption(flat: str) -> bool:
    return (
        bool(RE_STANDALONE_TABLE_CAPTION.match(flat))
        and len(flat) <= 120
        and not RE_PROSE_NOT_CAPTION.search(flat)
    )


def is_subclause_label(lbl: str) -> bool:
    return bool(lbl) and (lbl.startswith('(') or lbl.endswith(')'))


def resolve_references(nodes):
    """Exact context-aware reference resolution. Ambiguous or missing refs go to unresolved_references."""
    # Index exact normalized keys -> list of (node_id, kind).
    by_kind_key = {}
    for n in nodes:
        lbl = n.get('label')
        title = n.get('title') or ''
        nk_lbl = norm_label_exact(lbl) if lbl else ''
        if nk_lbl:
            if n['kind'] == 'table' and nk_lbl.startswith('table '):
                by_kind_key.setdefault(('table', nk_lbl.split(' ', 1)[1]), []).append(n['id'])
            elif n['kind'] in ('clause', 'heading'):
                by_kind_key.setdefault(('clause', nk_lbl), []).append(n['id'])
                by_kind_key.setdefault(('paragraph', nk_lbl), []).append(n['id'])
        # Index explicit Annexure/Annex/Appendix/Schedule headings using EXACT token match!
        if n['kind'] in ('heading', 'clause'):
            m = re.match(
                r'^(annexure|annex|appendix|schedule)\s*[-–:]?\s*([IVXLC]+(?:\(\d+\))?|\d{1,2}(?:\(\d+\))?|[A-Z](?![a-z]))\b',
                title.strip(),
                re.IGNORECASE,
            )
            if m:
                kind_key = 'annex' if m.group(1).lower().startswith('annex') else m.group(1).lower()
                id_key = norm_label_exact(m.group(2))
                by_kind_key.setdefault((kind_key, id_key), []).append(n['id'])

    edges = []
    unresolved = []
    seen = set()
    for n in nodes:
        if n['kind'] in ('caption',):
            continue
        text = n['text']
        for ref_kind, rx in RE_REF_TARGET:
            for m in rx.finditer(text):
                raw_ref = m.group(0)
                val = norm_label_exact(m.group(1))
                raw_cands = list(dict.fromkeys(by_kind_key.get((ref_kind, val), [])))
                if raw_cands == [n['id']]:
                    continue  # Heading/clause naming itself is not a cross-reference.
                cands = [tid for tid in raw_cands if tid != n['id']]
                if len(cands) == 1:
                    key = (n['id'], cands[0], 'REFERENCES', ref_kind, val)
                    if key not in seen:
                        seen.add(key)
                        edges.append({
                            'from': n['id'], 'to': cands[0], 'type': 'REFERENCES',
                            'ref_text': raw_ref, 'ref_kind': ref_kind, 'ref_key': val,
                        })
                elif len(cands) > 1:
                    unresolved.append({
                        'from': n['id'], 'pages': n['pages'], 'ref_text': raw_ref,
                        'ref_kind': ref_kind, 'reason': 'ambiguous', 'candidates': cands,
                    })
                else:
                    # Only record missing internal targets when not clearly referencing an external Act/circular.
                    unresolved.append({
                        'from': n['id'], 'pages': n['pages'], 'ref_text': raw_ref,
                        'ref_kind': ref_kind, 'reason': 'not_found', 'candidates': [],
                    })
    return edges, unresolved


def _load_rapidocr():
    from services.extraction.models import build
    ocr_fn, meta = build('rapidocr')
    return ocr_fn, meta


def _group_ocr_lines_to_blocks(ocr_out, page_h, page_w):
    """Sort OCR spans in reading order and group vertically close lines into paragraph blocks."""
    scale_x = page_w / max(1.0, float(ocr_out['frame']['width']))
    scale_y = page_h / max(1.0, float(ocr_out['frame']['height']))
    items = []
    for sp in ocr_out['spans']:
        poly = sp['polygon']
        xs = [p[0] * scale_x for p in poly]
        ys = [p[1] * scale_y for p in poly]
        bbox = [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
        txt = ocr_out['text'][sp['start']:sp['end']]
        items.append({
            'text': txt,
            'bbox': bbox,
            'polygon_px': poly,
            'confidence': float(sp['confidence']),
        })
    items.sort(key=lambda x: (round(x['bbox'][1] / 6) * 6, x['bbox'][0]))
    if not items:
        return []
    blocks = []
    cur = [items[0]]
    for it in items[1:]:
        prev = cur[-1]
        lh = max(6.0, prev['bbox'][3] - prev['bbox'][1])
        gap_y = it['bbox'][1] - prev['bbox'][3]
        # Start new block on large vertical gap or clear indent/heading change
        if gap_y > lh * 1.15 or it['bbox'][1] < prev['bbox'][1] - 4.0:
            blocks.append(cur)
            cur = [it]
        else:
            cur.append(it)
    blocks.append(cur)

    out = []
    for grp in blocks:
        raw_t = '\n'.join(x['text'] for x in grp)
        confs = [x['confidence'] for x in grp]
        x0 = min(x['bbox'][0] for x in grp)
        y0 = min(x['bbox'][1] for x in grp)
        x1 = max(x['bbox'][2] for x in grp)
        y1 = max(x['bbox'][3] for x in grp)
        out.append({
            'kind': 'text',
            'original_text': raw_t,
            'text': normalize_text(raw_t),
            'bbox': [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
            'method': 'rapidocr',
            'ocr_confidence': round(sum(confs) / len(confs), 4),
            'ocr_min_confidence': round(min(confs), 4),
            'ocr_line_count': len(grp),
            'is_bold': False,
            'max_size': 0.0,
            'min_size': 0.0,
            'low_conf_lines': [
                {'text': x['text'], 'bbox': x['bbox'], 'confidence': round(x['confidence'], 4)}
                for x in grp if x['confidence'] < OCR_LOW_CONF
            ],
        })
    return out


def deduplicate_metadata_tables(stream, page_heights):
    """Suppress repeating top/bottom metadata tables (>=3 pages) while keeping body tables intact."""
    sig_pages = {}
    for it in stream:
        if it['kind'] != 'table':
            continue
        ph = page_heights[it['page']]
        in_margin = it['bbox'][3] < ph * 0.28 or it['bbox'][1] > ph * 0.78
        if in_margin:
            sig = table_signature(it['rows'])
            sig_pages.setdefault(sig, set()).add(it['page'])
    repeating_sigs = {sig for sig, pgs in sig_pages.items() if len(pgs) >= 3}
    kept, suppressed = [], []
    seen_first = set()
    for it in stream:
        if it['kind'] == 'table':
            sig = table_signature(it['rows'])
            ph = page_heights[it['page']]
            in_margin = it['bbox'][3] < ph * 0.28 or it['bbox'][1] > ph * 0.78
            if sig in repeating_sigs and in_margin:
                if sig in seen_first:
                    suppressed.append({
                        'page': it['page'], 'kind': 'repeating_metadata_table',
                        'bbox': it['bbox'], 'signature': sig, 'preview': it['text'][:120],
                    })
                    continue
                seen_first.add(sig)
                it['is_metadata_header'] = True
        kept.append(it)
    return kept, suppressed


def reconstruct_pdf(pdf_path: Path, *, doc_key=None, enable_ocr=True, out_dir: Path = None):
    t0 = time.perf_counter()
    raw = pdf_path.read_bytes()
    digest = sha256(raw).hexdigest()
    key = doc_key or f'doc-{digest[:8]}'
    base_dir = (out_dir or OUT) / f'{key}-{digest[:12]}'
    canonical_path = base_dir / 'canonical.json'
    if canonical_path.exists():
        return json.loads(canonical_path.read_text(encoding='utf8'))
    base_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(stream=raw, filetype='pdf')
    page_heights = {i + 1: pg.rect.height for i, pg in enumerate(doc)}

    # Pass 1: detect repeating top/bottom header/footer text lines (>=3 pages).
    repeat_lines = Counter()
    for pg in doc:
        ph = pg.rect.height
        seen = set()
        for b in pg.get_text('blocks'):
            if b[6] != 0:
                continue
            if b[3] < ph * 0.11 or b[1] > ph * 0.89:
                for line in b[4].splitlines():
                    lt = re.sub(r'\s+', ' ', line).strip()
                    if lt and lt not in seen:
                        repeat_lines[lt] += 1
                        seen.add(lt)

    ocr_fn = None
    ocr_meta = None
    stream = []
    pages_meta = []
    suppressed_lines = []
    uncertain_regions = []
    all_sizes = []
    ocr_seconds = 0.0

    for pno, pg in enumerate(doc, 1):
        ph, pw = pg.rect.height, pg.rect.width
        page_area = max(1.0, ph * pw)
        imgs = pg.get_images(full=True)
        img_rects = [r for info in imgs for r in pg.get_image_rects(info[0])]
        img_area = sum(max(0.0, r.width * r.height) for r in img_rects)
        raw_txt = pg.get_text('text') or ''
        nonws = len(re.sub(r'\s+', '', raw_txt))
        mid_garble = len(re.findall(r'\b[A-Za-z]\s+[a-z]{3,}\b', raw_txt))
        page_ocr_needed = (nonws < 80 and len(imgs) > 0) or (img_area / page_area > 0.55 and nonws < 200)

        page_items = []
        page_method = 'native'
        page_ocr_conf = None
        page_ocr_error = None
        page_ocr_ran = False
        unreadable_flag = False

        if page_ocr_needed and enable_ocr:
            try:
                if ocr_fn is None:
                    ocr_fn, ocr_meta = _load_rapidocr()
                ot0 = time.perf_counter()
                ocr_out = ocr_fn(doc, pno)
                ocr_seconds += time.perf_counter() - ot0
                page_ocr_ran = True
                page_method = 'rapidocr'
                blocks = _group_ocr_lines_to_blocks(ocr_out, ph, pw)
                confs = [s['confidence'] for s in ocr_out['spans']]
                page_ocr_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
                if not blocks:
                    unreadable_flag = True
                    uncertain_regions.append({'page': pno, 'reason': 'ocr_empty_output', 'bbox': [0, 0, round(pw, 1), round(ph, 1)]})
                for blk in blocks:
                    blk['page'] = pno
                    if blk['low_conf_lines']:
                        for lc in blk['low_conf_lines']:
                            uncertain_regions.append({
                                'page': pno, 'reason': 'low_ocr_confidence',
                                'confidence': lc['confidence'], 'bbox': lc['bbox'], 'text': lc['text'][:120],
                            })
                    page_items.append(blk)
            except Exception as exc:
                page_ocr_error = f'{type(exc).__name__}: {str(exc)[:120]}'
                unreadable_flag = True
                uncertain_regions.append({'page': pno, 'reason': 'ocr_failed', 'error': page_ocr_error, 'bbox': [0, 0, round(pw, 1), round(ph, 1)]})
        elif page_ocr_needed and not enable_ocr:
            page_method = 'ocr_needed_disabled'
            unreadable_flag = True
            uncertain_regions.append({'page': pno, 'reason': 'ocr_disabled', 'bbox': [0, 0, round(pw, 1), round(ph, 1)]})
        else:
            # Native extraction: tables FIRST, then non-overlapping text blocks.
            found_tables = pg.find_tables().tables if hasattr(pg, 'find_tables') else []
            tbl_bboxes = []
            for t in found_tables:
                ext = t.extract()
                if not ext or len(ext) < 2 or max(len(r) for r in ext) < 2:
                    continue
                tbl_bboxes.append(t.bbox)
                clean_rows = [[normalize_text(c or '') for c in r] for r in ext]
                raw_rows = [[c or '' for c in r] for r in ext]
                md_tbl = table_to_md(clean_rows)
                page_items.append({
                    'kind': 'table', 'page': pno,
                    'bbox': [round(x, 1) for x in t.bbox],
                    'rows': clean_rows,
                    'raw_rows': raw_rows,
                    'headers': clean_rows[0] if clean_rows else [],
                    'nrows': len(clean_rows),
                    'ncols': max(len(r) for r in clean_rows),
                    'original_text': table_to_md(raw_rows),
                    'text': md_tbl,
                    'method': 'native_table',
                    'ocr_confidence': None,
                    'is_bold': False, 'max_size': 0.0, 'min_size': 0.0,
                })

            d = pg.get_text('dict')
            native_bboxes = list(tbl_bboxes)
            for blk in d.get('blocks', []):
                if blk.get('type') != 0:
                    continue
                bbox = blk['bbox']
                if any(bbox_overlaps(bbox, tb) for tb in tbl_bboxes):
                    continue
                raw_lines, max_sz, min_sz, bold_chars, total_chars = [], 0.0, 999.0, 0, 0
                for ln in blk.get('lines', []):
                    lt = ''.join(sp.get('text', '') for sp in ln.get('spans', [])).strip()
                    if not lt:
                        continue
                    flat_ln = re.sub(r'\s+', ' ', lt).strip()
                    y0, y1 = ln['bbox'][1], ln['bbox'][3]
                    if RE_PAGE_NUM.fullmatch(flat_ln) and (y1 < ph * 0.12 or y0 > ph * 0.88):
                        suppressed_lines.append({'page': pno, 'reason': 'page_number', 'text': flat_ln})
                        continue
                    if (y1 < ph * 0.11 or y0 > ph * 0.89) and repeat_lines.get(flat_ln, 0) >= 3:
                        suppressed_lines.append({'page': pno, 'reason': 'repeating_margin_line', 'text': flat_ln})
                        continue
                    raw_lines.append(lt)
                    for sp in ln.get('spans', []):
                        sz = float(sp.get('size', 0.0))
                        t_sp = sp.get('text', '').strip()
                        if t_sp:
                            max_sz = max(max_sz, sz)
                            min_sz = min(min_sz, sz)
                            total_chars += len(t_sp)
                            if sp.get('flags', 0) & 16 or 'Bold' in sp.get('font', ''):
                                bold_chars += len(t_sp)
                if not raw_lines:
                    continue
                orig_t = '\n'.join(raw_lines)
                norm_t = normalize_text(orig_t)
                if not norm_t:
                    continue
                all_sizes.append(max_sz)
                native_bboxes.append(bbox)
                page_items.append({
                    'kind': 'text', 'page': pno,
                    'bbox': [round(x, 1) for x in bbox],
                    'original_text': orig_t,
                    'text': norm_t,
                    'method': 'native_text',
                    'ocr_confidence': None,
                    'is_bold': total_chars > 0 and (bold_chars / total_chars) >= 0.7,
                    'max_size': round(max_sz, 1),
                    'min_size': round(min_sz if min_sz < 999 else max_sz, 1),
                })

            # Selective region OCR: ONLY if a large image region (>=15% of page) has NO native text inside it.
            if enable_ocr and img_rects:
                empty_large_imgs = [
                    r for r in img_rects
                    if (r.width * r.height) / page_area >= 0.15
                    and not any(bbox_overlaps([r.x0, r.y0, r.x1, r.y1], nb, tol=-2.0) for nb in native_bboxes)
                ]
                if empty_large_imgs:
                    try:
                        if ocr_fn is None:
                            ocr_fn, ocr_meta = _load_rapidocr()
                        ot0 = time.perf_counter()
                        ocr_out = ocr_fn(doc, pno)
                        ocr_seconds += time.perf_counter() - ot0
                        page_ocr_ran = True
                        region_blocks = _group_ocr_lines_to_blocks(ocr_out, ph, pw)
                        added_region = 0
                        for rb in region_blocks:
                            cx = (rb['bbox'][0] + rb['bbox'][2]) / 2
                            cy = (rb['bbox'][1] + rb['bbox'][3]) / 2
                            in_empty_img = any(ir.x0 <= cx <= ir.x1 and ir.y0 <= cy <= ir.y1 for ir in empty_large_imgs)
                            overlaps_native = any(bbox_overlaps(rb['bbox'], nb, tol=1.0) for nb in native_bboxes)
                            if in_empty_img and not overlaps_native:
                                rb['page'] = pno
                                page_items.append(rb)
                                added_region += 1
                                for lc in rb['low_conf_lines']:
                                    uncertain_regions.append({
                                        'page': pno, 'reason': 'low_ocr_confidence',
                                        'confidence': lc['confidence'], 'bbox': lc['bbox'], 'text': lc['text'][:120],
                                    })
                        if added_region:
                            page_method = 'hybrid_native_plus_rapidocr'
                    except Exception as exc:
                        page_ocr_error = f'{type(exc).__name__}: {str(exc)[:120]}'

        page_items.sort(key=lambda x: (round(x['bbox'][1] / 6) * 6, x['bbox'][0]))
        stream.extend(page_items)
        pages_meta.append({
            'page': pno,
            'width': round(pw, 1),
            'height': round(ph, 1),
            'raw_native_nonws': nonws,
            'images': len(imgs),
            'image_area_ratio': round(img_area / page_area, 3),
            'garble_hits': mid_garble,
            'ocr_needed': page_ocr_needed,
            'ocr_ran': page_ocr_ran,
            'ocr_confidence': page_ocr_conf,
            'ocr_error': page_ocr_error,
            'unreadable': unreadable_flag,
            'method': page_method,
            'items_count': len(page_items),
        })

    body_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    # Deduplicate repeating margin metadata tables (never substantive body clauses!).
    stream, suppressed_metadata = deduplicate_metadata_tables(stream, page_heights)

    # Expand multi-clause blocks into sub-clause starts cleanly.
    expanded = []
    for it in stream:
        if it['kind'] == 'table':
            expanded.append(it)
            continue
        parts = RE_SUBCLAUSE_SPLIT.split(it['text'])
        orig_parts = RE_SUBCLAUSE_SPLIT.split(it['original_text'])
        if len(parts) == len(orig_parts) and len(parts) > 1:
            for p_norm, p_orig in zip(parts, orig_parts):
                p_norm = p_norm.strip()
                if p_norm:
                    expanded.append(dict(it, text=p_norm, original_text=p_orig.strip()))
        elif len(parts) > 1:
            for p_norm in parts:
                p_norm = p_norm.strip()
                if p_norm:
                    expanded.append(dict(it, text=p_norm, original_text=p_norm))
        else:
            expanded.append(it)

    # Build hierarchical nodes + footnotes + tables + cross-page continuations.
    nodes = []
    edges = []
    section_stack = []
    active_parent_clause = None
    last_clause_idx = None
    pending_caption = None
    node_seq = span_seq = table_seq = 0
    footnotes_by_page = {}

    def add_node(kind, title, text, orig_text, page, label=None, rows=None, headers=None, bbox=None,
                 method='native_text', ocr_conf=None, parent_override=None, is_meta=False):
        nonlocal node_seq
        node_seq += 1
        nid = f'{key}:N{node_seq:03d}'
        parent_id = parent_override or (section_stack[-1][1] if section_stack else None)
        node = {
            'id': nid, 'kind': kind, 'label': label, 'title': title,
            'pages': [page], 'text': text, 'original_text': orig_text,
            'section_path': [s[1] for s in section_stack],
            'parent_id': parent_id, 'bbox': bbox,
            'method': method, 'ocr_confidence': ocr_conf,
            'is_metadata_header': is_meta,
            'spans': [],
        }
        if rows is not None:
            node['rows'] = rows
            node['headers'] = headers or (rows[0] if rows else [])
            node['nrows'] = len(rows)
            node['ncols'] = max((len(r) for r in rows), default=0)
        nodes.append(node)
        if parent_id:
            edges.append({'from': parent_id, 'to': nid, 'type': 'CONTAINS'})
        return len(nodes) - 1

    for it in expanded:
        pno = it['page']
        ph = page_heights[pno]
        if it['kind'] == 'table':
            table_seq += 1
            tnum = None
            title = f'Table-{table_seq}'
            if pending_caption and pno in (pending_caption[0], pending_caption[0] + 1):
                m = RE_TABLE_NUM.search(pending_caption[1])
                if m:
                    tnum = m.group(1)
                    title = pending_caption[1][:120]
            pending_caption = None
            lbl = f'Table {tnum}' if tnum else f'Table-{table_seq}'
            add_node('table', title, it['text'], it['original_text'], pno,
                     label=lbl, rows=it['rows'], headers=it['headers'], bbox=it['bbox'],
                     method=it['method'], ocr_conf=it['ocr_confidence'],
                     is_meta=bool(it.get('is_metadata_header')))
            last_clause_idx = None
            continue

        txt = it['text']
        orig_txt = it['original_text']
        flat = re.sub(r'\s+', ' ', txt).strip()

        # Footnote detection (bottom band or distinctly smaller font + marker)
        if (
            it['method'] == 'native_text'
            and it['bbox'][1] > ph * 0.80
            and RE_FOOTNOTE_START.match(flat)
            and (it['min_size'] < body_size - 0.8 or flat.startswith(('*', '†', '‡')) or flat.lower().startswith('note:'))
        ):
            idx = add_node('footnote', flat[:100], flat, orig_txt, pno,
                           label=flat.split()[0][:10], bbox=it['bbox'],
                           method=it['method'], ocr_conf=it['ocr_confidence'])
            footnotes_by_page.setdefault(pno, []).append(nodes[idx]['id'])
            # Attach HAS_FOOTNOTE edge to most recent substantive node on same page if present.
            for prev_n in reversed(nodes[:idx]):
                if pno in prev_n['pages'] and prev_n['kind'] in ('clause', 'table', 'paragraph'):
                    edges.append({'from': prev_n['id'], 'to': nodes[idx]['id'], 'type': 'HAS_FOOTNOTE', 'page': pno})
                    break
            continue

        # Standalone table caption ONLY (never prose sentences referencing a table).
        if is_standalone_table_caption(flat):
            pending_caption = (pno, flat)
            lbl = f'Table {RE_TABLE_NUM.search(flat).group(1)}'
            add_node('caption', flat[:120], flat, orig_txt, pno, label=lbl, bbox=it['bbox'],
                     method=it['method'], ocr_conf=it['ocr_confidence'])
            last_clause_idx = None
            continue

        if pending_caption and len(flat) > 60:
            pending_caption = None

        mc = RE_CLAUSE.match(flat)
        if mc:
            lbl = mc.group('num').rstrip('.').strip()
            is_sub = is_subclause_label(lbl)
            if len(flat) < 140 and (it['is_bold'] or flat.endswith(':')) and not is_sub:
                idx = add_node('heading', flat[:140], flat, orig_txt, pno, label=lbl, bbox=it['bbox'],
                               method=it['method'], ocr_conf=it['ocr_confidence'])
                section_stack = [s for s in section_stack if s[0] < 2]
                section_stack.append((2, nodes[idx]['id']))
                active_parent_clause = None
                last_clause_idx = None
            elif is_sub and active_parent_clause is not None:
                parent_id, parent_lbl = active_parent_clause
                full_lbl = f'{parent_lbl}{lbl}' if parent_lbl else lbl
                idx = add_node('clause', f'{full_lbl}: {flat[:100]}', flat, orig_txt, pno,
                               label=full_lbl, bbox=it['bbox'], method=it['method'],
                               ocr_conf=it['ocr_confidence'], parent_override=parent_id)
                last_clause_idx = idx
            else:
                idx = add_node('clause', f'{lbl}: {flat[:100]}', flat, orig_txt, pno,
                               label=lbl, bbox=it['bbox'], method=it['method'], ocr_conf=it['ocr_confidence'])
                if not is_sub:
                    active_parent_clause = (nodes[idx]['id'], lbl)
                last_clause_idx = idx
            continue

        is_major = (
            RE_HEADING_PREFIX.match(flat) and len(flat) < 150
        ) or (
            it['is_bold'] and len(flat) < 110 and not flat.endswith('.')
        ) or (
            it['max_size'] > 0 and it['max_size'] >= body_size + 2.0 and len(flat) < 120
        )
        if is_major:
            lvl = 1 if (it['max_size'] >= body_size + 2.0 or RE_HEADING_PREFIX.match(flat)) else 2
            section_stack = [s for s in section_stack if s[0] < lvl]
            idx = add_node('heading', flat[:140], flat, orig_txt, pno, label=flat[:40], bbox=it['bbox'],
                           method=it['method'], ocr_conf=it['ocr_confidence'])
            section_stack.append((lvl, nodes[idx]['id']))
            active_parent_clause = None
            last_clause_idx = None
            continue

        if last_clause_idx is not None:
            prev = nodes[last_clause_idx]
            prev_page = prev['pages'][-1]
            same_or_next = pno in (prev_page, prev_page + 1)
            prev_incomplete = not RE_TERMINAL.search(prev['text'])
            if same_or_next and (prev_incomplete or RE_CONT_START.match(flat)):
                if pno not in prev['pages']:
                    prev['pages'].append(pno)
                    edges.append({'from': prev['id'], 'to': prev['id'], 'type': 'CONTINUES_ON',
                                  'from_page': prev_page, 'to_page': pno})
                prev['text'] = prev['text'] + ' ' + flat
                prev['original_text'] = prev['original_text'] + '\n' + orig_txt
                if it['method'] == 'rapidocr' and prev['method'] != 'rapidocr':
                    prev['method'] = 'hybrid_native_plus_rapidocr'
                continue

        last_clause_idx = add_node('paragraph', flat[:100], flat, orig_txt, pno, bbox=it['bbox'],
                                   method=it['method'], ocr_conf=it['ocr_confidence'])

    # Assign disjoint document-scoped span IDs (preserving per-span method & confidence).
    for n in nodes:
        if n['kind'] == 'table':
            span_seq += 1
            n['spans'].append({
                'id': f'{key}:S{span_seq:03d}', 'pages': n['pages'],
                'text': n['text'], 'original_text': n['original_text'],
                'kind': 'table', 'method': n['method'], 'ocr_confidence': n['ocr_confidence'],
            })
        else:
            sents = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9(“"\(])', n['text'])
            merged = []
            for s in sents:
                s = s.strip()
                if not s:
                    continue
                if merged and re.search(r'(?:Rs|No|e\.g|i\.e|viz|Sec|Mr|Mrs|Dr|etc)\.$', merged[-1], re.I):
                    merged[-1] += ' ' + s
                else:
                    merged.append(s)
            for s in (merged or [n['text']]):
                span_seq += 1
                n['spans'].append({
                    'id': f'{key}:S{span_seq:03d}', 'pages': n['pages'],
                    'text': s, 'kind': 'sentence',
                    'method': n['method'], 'ocr_confidence': n['ocr_confidence'],
                })

    # Exact, context-aware reference resolution (no substring fanout!).
    ref_edges, unresolved_refs = resolve_references(nodes)
    edges.extend(ref_edges)

    elapsed = round(time.perf_counter() - t0, 3)

    # Artifact 1: canonical.json
    canonical = {
        'schema': 2,
        'doc_key': key,
        'file': pdf_path.name,
        'sha256': digest,
        'pages': len(doc),
        'ocr_engine': ocr_meta,
        'ocr_needed_pages': [p['page'] for p in pages_meta if p['ocr_needed']],
        'ocr_ran_pages': [p['page'] for p in pages_meta if p['ocr_ran']],
        'unreadable_pages': [p['page'] for p in pages_meta if p['unreadable']],
        'uncertain_regions': uncertain_regions,
        'suppressed_metadata_tables': suppressed_metadata,
        'suppressed_margin_lines_count': len(suppressed_lines),
        'suppressed_margin_lines_sample': suppressed_lines[:20],
        'node_counts': dict(Counter(n['kind'] for n in nodes)),
        'edge_counts': dict(Counter(e['type'] for e in edges)),
        'unresolved_references_count': len(unresolved_refs),
        'unresolved_references': unresolved_refs,
        'total_spans': span_seq,
        'elapsed_seconds': elapsed,
        'ocr_seconds': round(ocr_seconds, 3),
        'pages_meta': pages_meta,
        'nodes': nodes,
    }

    # Artifact 2: document.md (derived human-readable hierarchical Markdown)
    md = [
        f'# {pdf_path.name} (`{key}`, SHA-256 `{digest[:12]}`)',
        f'*Pages: {len(doc)} | OCR pages run: {len(canonical["ocr_ran_pages"])} | Unreadable: {len(canonical["unreadable_pages"])} | Unresolved refs: {len(unresolved_refs)}*\n',
    ]
    for n in nodes:
        pstr = f"p.{n['pages'][0]}" if len(n['pages']) == 1 else f"p.{n['pages'][0]}–{n['pages'][-1]}"
        badge = f" `[OCR {n['ocr_confidence']:.2f}]`" if n['method'] == 'rapidocr' and n['ocr_confidence'] is not None else ''
        meta_tag = ' `[metadata]`' if n.get('is_metadata_header') else ''
        if n['kind'] == 'heading':
            md.append(f"\n## [{n['id']}] {n['text']} ({pstr}){badge}\n")
        elif n['kind'] == 'table':
            md.append(f"\n### [{n['id']}] {n['title']} ({pstr}){meta_tag}\n\n{n['text']}\n")
        elif n['kind'] == 'clause':
            md.append(f"\n**[{n['id']}] {n['label']} ({pstr}){badge}:** {n['text']}\n")
        elif n['kind'] == 'footnote':
            md.append(f"\n> **Footnote [{n['id']}] ({pstr}):** {n['text']}\n")
        elif n['kind'] == 'caption':
            md.append(f"\n*[{n['id']}] {n['text']} ({pstr})*\n")
        else:
            md.append(f"\n[{n['id']}] ({pstr}){badge} {n['text']}\n")

    # Artifact 3: graph.json
    graph = {
        'schema': 2,
        'doc_key': key,
        'sha256': digest,
        'nodes': [
            {
                'id': n['id'], 'kind': n['kind'], 'label': n['label'],
                'title': n['title'], 'pages': n['pages'], 'parent_id': n['parent_id'],
                'method': n['method'],
            }
            for n in nodes
        ],
        'edges': edges,
        'unresolved_references': unresolved_refs,
        'edge_counts': canonical['edge_counts'],
    }

    canonical_path.write_text(json.dumps(canonical, indent=2), encoding='utf8')
    (base_dir / 'document.md').write_text('\n'.join(md), encoding='utf8')
    (base_dir / 'graph.json').write_text(json.dumps(graph, indent=2), encoding='utf8')
    doc.close()
    return canonical
