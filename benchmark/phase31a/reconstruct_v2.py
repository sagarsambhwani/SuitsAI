"""Phase 31A — reconstruct_v2.py: ONLY approved generic fixes #2 (sub-clauses) and #3 (table captions).

No OCR engine added, no document-specific vocabulary, no graph DB.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'data' / 'phase31a' / 'recon_fixed'

# Generic structural numbering patterns (supports decimal 1.1 / 2.3.1, alpha-suffix 76M, sub-clauses (1)/(a)/(i)).
RE_CLAUSE = re.compile(
    r'^(?:(?:\u201c|")?\s*)?'
    r'(?P<num>\d{1,3}[A-Z]?\.(?:\d+\.)*|\d{1,3}[A-Z]\.|\d{1,2}\.(?=\s+[A-Z])|\(\d{1,2}[a-z]?\)|\([a-z]\)|[ivx]{1,4}\))',
)
RE_SUBCLAUSE_SPLIT = re.compile(
    r'\n(?=(?:\(\d{1,2}[a-z]?\)|\([a-z]\)|\d{1,3}[A-Z]?(?:\.\d+)*\.\s|[ivx]{1,4}\)\s))'
)
RE_HEADING = re.compile(
    r'^(?:[A-Z]{1,3}\.\d+\s+\S|Chapter\s+[IVXLC\d]+|Section\s+[IVXLC\d]+|Part\s+[IVXLC\d]+|'
    r'Schedule\s+[IVXLC\d]+|Appendix\s+[IVXLC\d]+|Annexure\s*[–-]\s*[A-Z\d]+|Annex\s+[IVXLC]+(?:\(\d+\))?\s*[–-])',
    re.IGNORECASE,
)
RE_PAGE_NUM = re.compile(r'^(?:page\s+\d+\s+of\s+\d+|\d{1,3})$', re.IGNORECASE)
# FIX #3: Standalone table caption ONLY (rejects prose sentences referencing a table!).
RE_STANDALONE_TABLE_CAPTION = re.compile(
    r'^Table\s*[-–]?\s*(\d{1,2}[A-Z]?)\s*(?:[:.\-–]\s*.{0,100})?$',
    re.IGNORECASE,
)
RE_PROSE_NOT_CAPTION = re.compile(
    r'\b(?:of annex(?:ure)?|as per|refer(?:red)?|shall|must|mandatorily|mentioned in|given in|shown in|above|below\.)\b',
    re.IGNORECASE,
)
RE_TABLE_LABEL = re.compile(r'\bTable\s*[-–]?\s*(\d{1,2}[A-Z]?)\b', re.IGNORECASE)
RE_REF_PARA = re.compile(r'\b(?:paragraphs?|paras?|clauses?|sections?)\s+(\d{1,3}[A-Z]?(?:\.\d+)*)(?:\s*(?:,|and|&)\s*(\d{1,3}[A-Z]?(?:\.\d+)*))?', re.IGNORECASE)
RE_REF_TABLE = re.compile(r'\bTable\s*[-–]?\s*(\d{1,2}[A-Z]?)\b', re.IGNORECASE)
RE_REF_ANNEX = re.compile(r'\bAnnex(?:ure)?\s*[-–]?\s*([IVXLC]+(?:\(\d+\))?|[A-Z]|\d+)', re.IGNORECASE)
RE_TERMINAL = re.compile(r'[.?!:;”"\)]\s*$')


def clean_text(s):
    s = s.replace('\uf0b7', '- ').replace('\u2022', '- ').replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    s = re.sub(r'([A-Za-z])-\s+([a-z])', r'\1-\2', s)
    return s.strip()


def table_to_md(rows):
    if not rows:
        return ''
    norm_rows = []
    ncols = max(len(r) for r in rows)
    for r in rows:
        cells = [re.sub(r'\s+', ' ', (c or '').replace('\uf0b7', '• ')).strip().replace('|', '\\|') for c in r]
        cells += [''] * (ncols - len(cells))
        norm_rows.append(cells)
    header = norm_rows[0]
    lines = ['| ' + ' | '.join(header) + ' |', '| ' + ' | '.join(['---'] * ncols) + ' |']
    for r in norm_rows[1:]:
        lines.append('| ' + ' | '.join(r) + ' |')
    return '\n'.join(lines)


def bbox_overlaps(a, b, tol=2.0):
    return not (a[2] <= b[0] + tol or a[0] >= b[2] - tol or a[3] <= b[1] + tol or a[1] >= b[3] - tol)


def is_header_or_footer(text, y0, y1, page_h, repeat_lines):
    t = re.sub(r'\s+', ' ', text).strip()
    if not t:
        return True
    if RE_PAGE_NUM.fullmatch(t):
        return True
    if (y1 < page_h * 0.11 or y0 > page_h * 0.89) and repeat_lines.get(t, 0) >= 3:
        return True
    return False


def is_standalone_table_caption(flat: str) -> bool:
    if not RE_STANDALONE_TABLE_CAPTION.match(flat):
        return False
    if len(flat) > 120:
        return False
    if RE_PROSE_NOT_CAPTION.search(flat):
        return False
    return True


def is_subclause_label(lbl: str) -> bool:
    return bool(lbl) and (lbl.startswith('(') or lbl.endswith(')'))


def reconstruct_pdf(pdf_path: Path, prefix: str):
    raw = pdf_path.read_bytes()
    digest = sha256(raw).hexdigest()
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / f'{prefix}-{digest[:12]}.json'
    if cache.exists():
        return json.loads(cache.read_text(encoding='utf8'))

    doc = pymupdf.open(stream=raw, filetype='pdf')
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

    pages_meta = []
    stream = []
    all_sizes = []
    for pno, pg in enumerate(doc, 1):
        ph, pw = pg.rect.height, pg.rect.width
        page_area = max(1.0, ph * pw)
        imgs = pg.get_images(full=True)
        img_area = sum(r.width * r.height for info in imgs for r in pg.get_image_rects(info[0]))
        raw_txt = pg.get_text('text') or ''
        nonws = len(re.sub(r'\s+', '', raw_txt))
        # Generic spacing-anomaly heuristic (no doc-specific words!)
        mid_garble = len(re.findall(r'\b[A-Za-z]\s+[a-z]{3,}\b', raw_txt))
        ocr_needed = (nonws < 80 and len(imgs) > 0) or (img_area / page_area > 0.55 and nonws < 200)

        found_tables = pg.find_tables().tables if hasattr(pg, 'find_tables') else []
        tbl_items, tbl_bboxes = [], []
        for t in found_tables:
            ext = t.extract()
            if not ext or len(ext) < 2 or max(len(r) for r in ext) < 2:
                continue
            tbl_bboxes.append(t.bbox)
            tbl_items.append({
                'kind': 'table', 'page': pno, 'bbox': [round(x, 1) for x in t.bbox],
                'rows': [[clean_text(c or '') for c in r] for r in ext],
                'text': table_to_md(ext), 'is_bold': False, 'max_size': 0.0,
            })

        d = pg.get_text('dict')
        page_items = list(tbl_items)
        for blk in d.get('blocks', []):
            if blk.get('type') != 0:
                continue
            bbox = blk['bbox']
            if any(bbox_overlaps(bbox, tb) for tb in tbl_bboxes):
                continue
            lines_out, max_sz, bold_chars, total_chars = [], 0.0, 0, 0
            for ln in blk.get('lines', []):
                lt = ''.join(sp.get('text', '') for sp in ln.get('spans', [])).strip()
                if not lt or is_header_or_footer(lt, ln['bbox'][1], ln['bbox'][3], ph, repeat_lines):
                    continue
                lines_out.append(lt)
                for sp in ln.get('spans', []):
                    sz = float(sp.get('size', 0.0))
                    max_sz = max(max_sz, sz)
                    tsp = sp.get('text', '').strip()
                    if tsp:
                        total_chars += len(tsp)
                        if sp.get('flags', 0) & 16 or 'Bold' in sp.get('font', ''):
                            bold_chars += len(tsp)
            if not lines_out:
                continue
            txt = clean_text('\n'.join(lines_out))
            if not txt:
                continue
            all_sizes.append(max_sz)
            page_items.append({
                'kind': 'text', 'page': pno, 'bbox': [round(x, 1) for x in bbox],
                'text': txt, 'is_bold': total_chars > 0 and (bold_chars / total_chars) >= 0.7,
                'max_size': round(max_sz, 1),
            })

        page_items.sort(key=lambda x: (round(x['bbox'][1] / 6) * 6, x['bbox'][0]))
        stream.extend(page_items)
        pages_meta.append({
            'page': pno, 'nonws_chars': nonws, 'images': len(imgs),
            'image_area_ratio': round(img_area / page_area, 3),
            'tables_found': len(tbl_items), 'garble_hits': mid_garble, 'ocr_needed': ocr_needed,
        })

    body_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    # FIX #2: generic sub-clause splitting + parent clause linking!
    expanded = []
    for it in stream:
        if it['kind'] == 'table':
            expanded.append(it)
            continue
        for p in RE_SUBCLAUSE_SPLIT.split(it['text']):
            p = p.strip()
            if p:
                expanded.append(dict(it, text=p))

    nodes, edges = [], []
    section_stack = []
    active_parent_clause = None
    node_seq = span_seq = table_seq = 0
    last_clause_idx = None
    pending_table_caption = None  # (page, caption_text)

    def add_node(kind, title, text, page, label=None, rows=None, bbox=None, parent_override=None):
        nonlocal node_seq
        node_seq += 1
        nid = f'{prefix}-N{node_seq:03d}'
        parent_id = parent_override or (section_stack[-1][1] if section_stack else None)
        node = {
            'id': nid, 'kind': kind, 'label': label, 'title': title,
            'pages': [page], 'text': text,
            'section_path': [s[1] for s in section_stack],
            'parent_id': parent_id, 'bbox': bbox, 'spans': [],
        }
        if rows is not None:
            node['rows'] = rows
        nodes.append(node)
        if parent_id:
            edges.append({'from': parent_id, 'to': nid, 'type': 'CONTAINS'})
        return len(nodes) - 1

    for it in expanded:
        if it['kind'] == 'table':
            table_seq += 1
            tnum = None
            title = f'Table-{table_seq}'
            # Only consume caption if it was on the SAME page (or top of next page)!
            if pending_table_caption and it['page'] in (pending_table_caption[0], pending_table_caption[0] + 1):
                m = RE_TABLE_LABEL.search(pending_table_caption[1])
                if m:
                    tnum = m.group(1)
                    title = pending_table_caption[1][:120]
            pending_table_caption = None
            lbl = f'Table {tnum}' if tnum else f'Table-{table_seq}'
            add_node('table', title, it['text'], it['page'], label=lbl, rows=it['rows'], bbox=it['bbox'])
            last_clause_idx = None
            continue

        txt = it['text']
        flat = re.sub(r'\s+', ' ', txt).strip()

        # FIX #3: standalone caption ONLY (never prose sentences referencing a table!)
        if is_standalone_table_caption(flat):
            pending_table_caption = (it['page'], flat)
            add_node('caption', flat[:120], flat, it['page'], label=f'Table {RE_TABLE_LABEL.search(flat).group(1)}', bbox=it['bbox'])
            last_clause_idx = None
            continue

        # Clear stale caption if unrelated substantial prose intervenes
        if pending_table_caption and len(flat) > 60:
            pending_table_caption = None

        mc = RE_CLAUSE.match(flat)
        if mc:
            lbl = mc.group('num').rstrip('.').strip()
            if len(flat) < 140 and (it['is_bold'] or flat.endswith(':')) and not is_subclause_label(lbl):
                idx = add_node('heading', flat[:140], flat, it['page'], label=lbl, bbox=it['bbox'])
                section_stack = [s for s in section_stack if s[0] < 2]
                section_stack.append((2, nodes[idx]['id']))
                active_parent_clause = None
                last_clause_idx = None
            elif is_subclause_label(lbl) and active_parent_clause is not None:
                # Child sub-clause linked under active parent clause!
                parent_id, parent_lbl = active_parent_clause
                full_lbl = f'{parent_lbl}{lbl}' if parent_lbl else lbl
                idx = add_node('clause', f'{full_lbl}: {flat[:100]}', flat, it['page'], label=full_lbl, bbox=it['bbox'], parent_override=parent_id)
                last_clause_idx = idx
            else:
                idx = add_node('clause', f'{lbl}: {flat[:100]}', flat, it['page'], label=lbl, bbox=it['bbox'])
                if not is_subclause_label(lbl):
                    active_parent_clause = (nodes[idx]['id'], lbl)
                last_clause_idx = idx
            continue

        is_major_heading = (
            RE_HEADING.match(flat) and len(flat) < 150
        ) or (
            it['is_bold'] and len(flat) < 110 and not flat.endswith('.')
        ) or (
            it['max_size'] >= body_size + 2.0 and len(flat) < 120
        )
        if is_major_heading:
            lvl = 1 if (it['max_size'] >= body_size + 2.0 or re.match(r'^(?:Chapter|Annex|Annexure|Schedule|Appendix)\b', flat, re.I)) else 2
            section_stack = [s for s in section_stack if s[0] < lvl]
            idx = add_node('heading', flat[:140], flat, it['page'], label=flat[:40], bbox=it['bbox'])
            section_stack.append((lvl, nodes[idx]['id']))
            active_parent_clause = None
            last_clause_idx = None
            continue

        if last_clause_idx is not None:
            prev = nodes[last_clause_idx]
            prev_page = prev['pages'][-1]
            same_or_next_page = it['page'] in (prev_page, prev_page + 1)
            prev_incomplete = not RE_TERMINAL.search(prev['text'])
            starts_cont = bool(re.match(r'^(?:[a-z(\[]|and\b|or\b|to\b|which\b|where\b|provided\b|However,|Further,|Accordingly,|In case|Explanation:)', flat))
            if same_or_next_page and (prev_incomplete or starts_cont):
                if it['page'] not in prev['pages']:
                    prev['pages'].append(it['page'])
                    edges.append({'from': prev['id'], 'to': prev['id'], 'type': 'CONTINUES_ON', 'from_page': prev_page, 'to_page': it['page']})
                prev['text'] = prev['text'] + ' ' + flat
                continue

        last_clause_idx = add_node('paragraph', flat[:100], flat, it['page'], bbox=it['bbox'])

    # Disjoint immutable span IDs
    for n in nodes:
        if n['kind'] == 'table':
            span_seq += 1
            n['spans'].append({'id': f'{prefix}-S{span_seq:03d}', 'pages': n['pages'], 'text': n['text'], 'kind': 'table'})
        elif n['kind'] in ('clause', 'paragraph', 'heading'):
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
                n['spans'].append({'id': f'{prefix}-S{span_seq:03d}', 'pages': n['pages'], 'text': s, 'kind': 'sentence'})

    by_label = {}
    for n in nodes:
        if n['label']:
            by_label.setdefault(re.sub(r'\s+', ' ', n['label']).casefold().strip(), []).append(n['id'])
    seen_ref = set()
    for n in nodes:
        txt = n['text']
        for m in RE_REF_PARA.finditer(txt):
            for grp in m.groups():
                if not grp:
                    continue
                for tgt in by_label.get(grp.casefold(), []):
                    if tgt != n['id'] and (n['id'], tgt, 'REFERENCES') not in seen_ref:
                        seen_ref.add((n['id'], tgt, 'REFERENCES'))
                        edges.append({'from': n['id'], 'to': tgt, 'type': 'REFERENCES', 'ref': f'ref {grp}'})
        for m in RE_REF_TABLE.finditer(txt):
            for tgt in by_label.get(f'table {m.group(1)}'.casefold(), []):
                if tgt != n['id'] and (n['id'], tgt, 'REFERENCES') not in seen_ref:
                    seen_ref.add((n['id'], tgt, 'REFERENCES'))
                    edges.append({'from': n['id'], 'to': tgt, 'type': 'REFERENCES', 'ref': f'Table {m.group(1)}'})
        for m in RE_REF_ANNEX.finditer(txt):
            rt = m.group(1).casefold()
            for n2 in nodes:
                if n2['id'] != n['id'] and n2['kind'] in ('heading', 'clause') and rt in (n2['title'] or '').casefold():
                    if (n['id'], n2['id'], 'REFERENCES') not in seen_ref:
                        seen_ref.add((n['id'], n2['id'], 'REFERENCES'))
                        edges.append({'from': n['id'], 'to': n2['id'], 'type': 'REFERENCES', 'ref': f'Annex {m.group(1)}'})

    result = {
        'prefix': prefix, 'file': pdf_path.name, 'sha256': digest, 'pages': len(doc),
        'ocr_needed_pages': [p['page'] for p in pages_meta if p['ocr_needed']],
        'pages_meta': pages_meta,
        'node_counts': dict(Counter(n['kind'] for n in nodes)),
        'edge_counts': dict(Counter(e['type'] for e in edges)),
        'total_spans': span_seq,
        'cross_page_nodes': [
            {'id': n['id'], 'label': n['label'], 'pages': n['pages'], 'preview': n['text'][:110]}
            for n in nodes if len(n['pages']) > 1
        ],
        'nodes': nodes, 'edges': edges,
    }
    cache.write_text(json.dumps(result, indent=2), encoding='utf8')
    doc.close()
    return result
