"""Phase 31 Prototype — Layers 1 & 2: Deterministic PDF reconstruction & structural graph (NO LLM)."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'data' / 'phase31p'
RULE_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/198461dac1f0.pdf')
POLICY_PDF = Path('F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf')

# Generic structural patterns (not document-specific).
RE_CLAUSE = re.compile(
    r'^(?:(?:\u201c|")?\s*)?'
    r'(?P<num>\d{1,3}[A-Z]?\.(?:\(\d+\))?|\d{1,2}\.(?=\s+[A-Z])|[ivx]{1,4}\)\s*(?:Scenario\s*\d+:?)?)',
)
RE_HEADING = re.compile(
    r'^(?:[A-Z]{1,3}\.\d+\s+\S|Chapter\s+[IVXLC\d]+|Annexure\s*[–-]\s*\d+|Annex\s+[IVXLC]+(?:\(\d+\))?\s*[–-]|Table\s*[-–]?\s*\d+\b)',
    re.IGNORECASE,
)
RE_PAGE_NUM = re.compile(r'^(?:page\s+\d+\s+of\s+\d+|\d{1,3})$', re.IGNORECASE)
RE_TABLE_LABEL = re.compile(r'\bTable\s*[-–]?\s*(\d+)\b', re.IGNORECASE)
RE_REF_PARA = re.compile(r'\bparagraphs?\s+(\d{1,3}[A-Z]?)(?:\s*(?:,|and|&)\s*(\d{1,3}[A-Z]?))?', re.IGNORECASE)
RE_REF_TABLE = re.compile(r'\bTable\s*[-–]?\s*(\d+)\b', re.IGNORECASE)
RE_REF_ANNEX = re.compile(r'\bAnnex(?:ure)?\s+([IVXLC]+(?:\(\d+\))?|\d+)', re.IGNORECASE)
RE_TERMINAL = re.compile(r'[.?!:;”"\)]\s*$')


def clean_text(s):
    s = s.replace('\uf0b7', '- ').replace('\u2022', '- ').replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    # Fix soft line-wrap spacing inside hyphens only when lowercase follows.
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
    lines = [
        '| ' + ' | '.join(header) + ' |',
        '| ' + ' | '.join(['---'] * ncols) + ' |',
    ]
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
    # Running header/footer band (top 9% or bottom 9% of page) repeating >= 3 pages.
    if (y1 < page_h * 0.11 or y0 > page_h * 0.89) and repeat_lines.get(t, 0) >= 3:
        return True
    if re.fullmatch(r'updated:\s*[a-z]+\s+\d{4}', t, re.IGNORECASE) and y1 < page_h * 0.15:
        return True
    return False


def reconstruct_pdf(pdf_path: Path, prefix: str):
    """prefix is 'R' (rule) or 'P' (policy) — disjoint immutable namespaces."""
    raw = pdf_path.read_bytes()
    digest = sha256(raw).hexdigest()
    cache = OUT / f'{prefix}-{digest[:12]}.json'
    OUT.mkdir(parents=True, exist_ok=True)
    if cache.exists():
        return json.loads(cache.read_text(encoding='utf8'))

    doc = pymupdf.open(stream=raw, filetype='pdf')
    # Pass 1: find repeating top/bottom lines to suppress running headers/footers cleanly.
    repeat_lines = Counter()
    for pg in doc:
        ph = pg.rect.height
        seen_on_page = set()
        for b in pg.get_text('blocks'):
            if b[6] != 0:
                continue
            if b[3] < ph * 0.11 or b[1] > ph * 0.89:
                for line in b[4].splitlines():
                    lt = re.sub(r'\s+', ' ', line).strip()
                    if lt and lt not in seen_on_page:
                        repeat_lines[lt] += 1
                        seen_on_page.add(lt)

    # Pass 2: page-by-page OCR triage + table extraction + ordered text blocks.
    pages_meta = []
    stream = []  # ordered list of dicts: {kind, page, bbox, text, is_bold, max_size, rows?}
    all_sizes = []
    for pno, pg in enumerate(doc, 1):
        ph, pw = pg.rect.height, pg.rect.width
        page_area = max(1.0, ph * pw)
        imgs = pg.get_images(full=True)
        img_area = 0.0
        for info in imgs:
            for r in pg.get_image_rects(info[0]):
                img_area += r.width * r.height
        raw_txt = pg.get_text('text') or ''
        nonws = len(re.sub(r'\s+', '', raw_txt))
        mid_garble = len(re.findall(r'\b[A-Z]\s+[a-z]{4,}\b|\b(?:EBT s|t he)\b', raw_txt))
        ocr_needed = (nonws < 80 and len(imgs) > 0) or (img_area / page_area > 0.55 and nonws < 200)

        # Extract tables deterministically first.
        found_tables = pg.find_tables().tables if hasattr(pg, 'find_tables') else []
        tbl_items = []
        tbl_bboxes = []
        for t in found_tables:
            ext = t.extract()
            if not ext or len(ext) < 2 or max(len(r) for r in ext) < 2:
                continue
            tbl_bboxes.append(t.bbox)
            tbl_items.append({
                'kind': 'table',
                'page': pno,
                'bbox': [round(x, 1) for x in t.bbox],
                'rows': [[clean_text(c or '') for c in r] for r in ext],
                'text': table_to_md(ext),
                'is_bold': False,
                'max_size': 0.0,
            })

        # Extract text blocks via dict to retain font size & bold hints.
        d = pg.get_text('dict')
        page_items = list(tbl_items)
        for blk in d.get('blocks', []):
            if blk.get('type') != 0:
                continue
            bbox = blk['bbox']
            if any(bbox_overlaps(bbox, tb) for tb in tbl_bboxes):
                continue
            lines_out = []
            max_sz = 0.0
            bold_chars = 0
            total_chars = 0
            for ln in blk.get('lines', []):
                lt = ''.join(sp.get('text', '') for sp in ln.get('spans', [])).strip()
                if not lt or is_header_or_footer(lt, ln['bbox'][1], ln['bbox'][3], ph, repeat_lines):
                    continue
                lines_out.append(lt)
                for sp in ln.get('spans', []):
                    sz = float(sp.get('size', 0.0))
                    max_sz = max(max_sz, sz)
                    t_sp = sp.get('text', '').strip()
                    if t_sp:
                        total_chars += len(t_sp)
                        if sp.get('flags', 0) & 16 or 'Bold' in sp.get('font', ''):
                            bold_chars += len(t_sp)
            if not lines_out:
                continue
            txt = clean_text('\n'.join(lines_out))
            if not txt:
                continue
            # Preserve exact leading clause number if merged line starts with paragraph text.
            all_sizes.append(max_sz)
            page_items.append({
                'kind': 'text',
                'page': pno,
                'bbox': [round(x, 1) for x in bbox],
                'text': txt,
                'is_bold': total_chars > 0 and (bold_chars / total_chars) >= 0.7,
                'max_size': round(max_sz, 1),
            })

        # Reading order: top-to-bottom, left-to-right.
        page_items.sort(key=lambda x: (round(x['bbox'][1] / 6) * 6, x['bbox'][0]))
        stream.extend(page_items)
        pages_meta.append({
            'page': pno,
            'nonws_chars': nonws,
            'images': len(imgs),
            'image_area_ratio': round(img_area / page_area, 3),
            'tables_found': len(tbl_items),
            'garble_hits': mid_garble,
            'ocr_needed': ocr_needed,
        })

    # Compute median body font size for heading detection.
    body_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    # Pass 3: group stream into hierarchical nodes (headings, clauses, tables) + stitch CONTINUES_ON!
    nodes = []
    edges = []
    section_stack = []  # [(level, node_id)]
    node_seq = 0
    span_seq = 0
    table_seq = 0
    current_heading = None
    last_clause_idx = None
    pending_table_caption = None

    def new_node_id():
        nonlocal node_seq
        node_seq += 1
        return f'{prefix}-N{node_seq:03d}'

    def add_node(kind, title, text, page, label=None, rows=None, bbox=None):
        nid = new_node_id()
        node = {
            'id': nid,
            'kind': kind,
            'label': label,
            'title': title,
            'pages': [page],
            'text': text,
            'section_path': [s[1] for s in section_stack],
            'parent_id': section_stack[-1][1] if section_stack else None,
            'bbox': bbox,
            'spans': [],
        }
        if rows is not None:
            node['rows'] = rows
        nodes.append(node)
        if node['parent_id']:
            edges.append({'from': node['parent_id'], 'to': nid, 'type': 'CONTAINS'})
        return len(nodes) - 1

    # Split text blocks into logical clause starts so multi-clause blocks don't swallow headings!
    expanded = []
    for it in stream:
        if it['kind'] == 'table':
            expanded.append(it)
            continue
        txt = it['text']
        # Split on blank-line or explicit numbered-clause starts (`\n76M. `, `\n4(25A) `, `\nii) `).
        parts = re.split(r'\n(?=(?:“|")?(?:\d{1,3}[A-Z]?\.\s|DA\.\d+\s|\d{1,2}\.\s+[A-Z]|Annex(?:ure)?\s+[IVXLC\d]|Table\s*[-–]?\s*\d+\b|[ivx]{1,4}\)\s*(?:Scenario|If\b|The\b|On\b|Customer\b)))', txt)
        for p in parts:
            p = p.strip()
            if p:
                expanded.append(dict(it, text=p))

    for it in expanded:
        if it['kind'] == 'table':
            table_seq += 1
            tnum = None
            if pending_table_caption:
                m = RE_TABLE_LABEL.search(pending_table_caption)
                if m:
                    tnum = m.group(1)
            lbl = f'Table {tnum}' if tnum else f'Table-{table_seq}'
            title = pending_table_caption or lbl
            pending_table_caption = None
            add_node('table', title[:160], it['text'], it['page'], label=lbl, rows=it['rows'], bbox=it['bbox'])
            last_clause_idx = None
            continue

        txt = it['text']
        flat = re.sub(r'\s+', ' ', txt).strip()

        # Table caption just before a table
        if re.match(r'^Table\s*[-–]?\s*\d+\b', flat, re.IGNORECASE) and len(flat) < 260:
            pending_table_caption = flat
            # Also attach caption text to document if not a huge paragraph
            add_node('caption', flat[:120], flat, it['page'], label=f'Table {RE_TABLE_LABEL.search(flat).group(1)}', bbox=it['bbox'])
            last_clause_idx = None
            continue

        # Detect major headings (bold & short, or larger font, or DA.x / Annexure / Chapter pattern)
        is_major_heading = (
            RE_HEADING.match(flat) and len(flat) < 150
        ) or (
            it['is_bold'] and len(flat) < 110 and not RE_CLAUSE.match(flat) and not flat.endswith('.')
        ) or (
            it['max_size'] >= body_size + 2.0 and len(flat) < 120
        )

        # Detect numbered clause (`76M.`, `85.`, `5.`, `ii)`)
        mc = RE_CLAUSE.match(flat)
        if mc:
            raw_num = mc.group('num').rstrip('.').strip()
            # Keep short labels clean (`76M`, `4`, `ii)`)
            lbl = raw_num
            # Detect whether this is a heading-only numbered section (e.g. "6. Dispute Resolution Process...:")
            if len(flat) < 140 and (it['is_bold'] or flat.endswith(':')):
                idx = add_node('heading', flat[:140], flat, it['page'], label=lbl, bbox=it['bbox'])
                section_stack = [s for s in section_stack if s[0] < 2]
                section_stack.append((2, nodes[idx]['id']))
                current_heading = flat[:140]
                last_clause_idx = None
            else:
                title = f"{lbl}: {flat[:100]}"
                idx = add_node('clause', title, flat, it['page'], label=lbl, bbox=it['bbox'])
                last_clause_idx = idx
            continue

        if is_major_heading:
            lvl = 1 if (it['max_size'] >= body_size + 2.0 or 'Annexure' in flat or 'Annex ' in flat or 'Chapter' in flat) else 2
            section_stack = [s for s in section_stack if s[0] < lvl]
            idx = add_node('heading', flat[:140], flat, it['page'], label=flat[:40], bbox=it['bbox'])
            section_stack.append((lvl, nodes[idx]['id']))
            current_heading = flat[:140]
            last_clause_idx = None
            continue

        # Cross-page or multi-paragraph CONTINUES_ON stitching!
        if last_clause_idx is not None:
            prev = nodes[last_clause_idx]
            prev_page = prev['pages'][-1]
            same_or_next_page = it['page'] in (prev_page, prev_page + 1)
            prev_incomplete = not RE_TERMINAL.search(prev['text'])
            starts_cont = bool(re.match(
                r'^(?:[a-z(\[]|and\b|or\b|to\b|which\b|where\b|provided\b|However,|Further,|Accordingly,|In case|In cases|For EBTs|The bank shall also|Explanation:|Customer (?:Right|Liability|Obligation))',
                flat,
            ))
            if same_or_next_page and (prev_incomplete or starts_cont):
                if it['page'] not in prev['pages']:
                    prev['pages'].append(it['page'])
                    edges.append({'from': prev['id'], 'to': prev['id'], 'type': 'CONTINUES_ON', 'from_page': prev_page, 'to_page': it['page']})
                prev['text'] = prev['text'] + ' ' + flat
                continue

        # Fallback: standalone paragraph/block node (preamble, header, signature, etc.)
        last_clause_idx = add_node('paragraph', flat[:100], flat, it['page'], bbox=it['bbox'])

    # Pass 4: assign disjoint immutable span IDs inside every clause/table/paragraph node.
    for n in nodes:
        if n['kind'] == 'table':
            span_seq += 1
            n['spans'].append({'id': f'{prefix}-S{span_seq:03d}', 'pages': n['pages'], 'text': n['text'], 'kind': 'table'})
        elif n['kind'] in ('clause', 'paragraph', 'heading'):
            # Sentence-level splitting (keeping abbreviations like Rs., No., e.g. intact).
            sents = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9(“"\(])', n['text'])
            merged = []
            for s in sents:
                s = s.strip()
                if not s:
                    continue
                if merged and re.search(r'(?:Rs|No|e\.g|i\.e|viz|Sec|Mr|Mrs|Dr|etc)\.$', merged[-1], re.IGNORECASE):
                    merged[-1] += ' ' + s
                else:
                    merged.append(s)
            for s in (merged or [n['text']]):
                span_seq += 1
                n['spans'].append({'id': f'{prefix}-S{span_seq:03d}', 'pages': n['pages'], 'text': s, 'kind': 'sentence'})

    # Pass 5: deterministic REFERENCES edges (paragraphs 76T, Table 1 & Table 2, Annex II(1)).
    by_label = {}
    for n in nodes:
        if n['label']:
            key = re.sub(r'\s+', ' ', n['label']).casefold().strip()
            by_label.setdefault(key, []).append(n['id'])

    seen_ref = set()
    for n in nodes:
        txt = n['text']
        for m in RE_REF_PARA.finditer(txt):
            for grp in m.groups():
                if not grp:
                    continue
                for target in by_label.get(grp.casefold(), []):
                    if target != n['id'] and (n['id'], target, 'REFERENCES') not in seen_ref:
                        seen_ref.add((n['id'], target, 'REFERENCES'))
                        edges.append({'from': n['id'], 'to': target, 'type': 'REFERENCES', 'ref': f'paragraph {grp}'})
        for m in RE_REF_TABLE.finditer(txt):
            lbl = f'table {m.group(1)}'
            for target in by_label.get(lbl, []):
                # Link to table node specifically when multiple exist (caption + table)
                if target != n['id'] and (n['id'], target, 'REFERENCES') not in seen_ref:
                    seen_ref.add((n['id'], target, 'REFERENCES'))
                    edges.append({'from': n['id'], 'to': target, 'type': 'REFERENCES', 'ref': f'Table {m.group(1)}'})
        for m in RE_REF_ANNEX.finditer(txt):
            ref_txt = m.group(1).casefold()
            for n2 in nodes:
                if n2['id'] != n['id'] and n2['kind'] in ('heading', 'clause') and ref_txt in (n2['title'] or '').casefold():
                    if (n['id'], n2['id'], 'REFERENCES') not in seen_ref:
                        seen_ref.add((n['id'], n2['id'], 'REFERENCES'))
                        edges.append({'from': n['id'], 'to': n2['id'], 'type': 'REFERENCES', 'ref': f'Annex {m.group(1)}'})

    # Render derived visual-hierarchy Markdown (human-readable view, never canonical!).
    md_lines = [f'# Reconstructed {prefix} Document (`{pdf_path.name}`, SHA-256 `{digest[:12]}`)\n']
    for n in nodes:
        pstr = f"p.{n['pages'][0]}" if len(n['pages']) == 1 else f"p.{n['pages'][0]}–{n['pages'][-1]}"
        if n['kind'] == 'heading':
            md_lines.append(f"\n## [{n['id']}] {n['text']} ({pstr})\n")
        elif n['kind'] == 'table':
            md_lines.append(f"\n### [{n['id']}] {n['title']} ({pstr})\n\n{n['text']}\n")
        elif n['kind'] == 'clause':
            md_lines.append(f"\n**[{n['id']}] {n['label']} ({pstr}):** {n['text']}\n")
        elif n['kind'] == 'caption':
            md_lines.append(f"\n*[{n['id']}] {n['text']} ({pstr})*\n")
        else:
            md_lines.append(f"\n[{n['id']}] ({pstr}) {n['text']}\n")

    edge_counts = Counter(e['type'] for e in edges)
    result = {
        'prefix': prefix,
        'file': pdf_path.name,
        'sha256': digest,
        'pages': len(doc),
        'ocr_needed_pages': [p['page'] for p in pages_meta if p['ocr_needed']],
        'pages_meta': pages_meta,
        'node_counts': dict(Counter(n['kind'] for n in nodes)),
        'edge_counts': dict(edge_counts),
        'total_spans': span_seq,
        'cross_page_nodes': [
            {'id': n['id'], 'label': n['label'], 'pages': n['pages'], 'preview': n['text'][:110]}
            for n in nodes if len(n['pages']) > 1
        ],
        'nodes': nodes,
        'edges': edges,
    }
    cache.write_text(json.dumps(result, indent=2), encoding='utf8')
    (OUT / f'{prefix}-{digest[:12]}.md').write_text('\n'.join(md_lines), encoding='utf8')
    # Also write stable symlinks/copies for downstream prototype scripts.
    name = 'rule' if prefix == 'R' else 'policy'
    (OUT / f'{name}.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    (OUT / f'{name}.md').write_text('\n'.join(md_lines), encoding='utf8')
    return result


def main():
    r = reconstruct_pdf(RULE_PDF, 'R')
    p = reconstruct_pdf(POLICY_PDF, 'P')
    stats = {}
    for label, d in (('rule', r), ('policy', p)):
        stats[label] = {
            'pages': d['pages'],
            'ocr_needed_pages': d['ocr_needed_pages'],
            'tables_found': sum(x['tables_found'] for x in d['pages_meta']),
            'node_counts': d['node_counts'],
            'edge_counts': d['edge_counts'],
            'total_spans': d['total_spans'],
            'cross_page_nodes': d['cross_page_nodes'],
        }
    (OUT / 'reconstruction_stats.json').write_text(json.dumps(stats, indent=2), encoding='utf8')
    print(json.dumps(stats, indent=2))
    print('\n=== KEY CROSS-PAGE RULE NODES ===')
    for x in r['cross_page_nodes']:
        print(' ', x['id'], x['label'], x['pages'], repr(x['preview'][:90]))
    print('\n=== POLICY TABLES ===')
    for n in p['nodes']:
        if n['kind'] == 'table':
            print(' ', n['id'], n['label'], n['pages'], repr(n['title'][:90]))


if __name__ == '__main__':
    main()
