"""Lightweight local side-by-side HTML visual inspection viewer (no server, no CDN)."""
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = ROOT / "data" / "reconstruction_viewer"
THUMB_DPI = 110


def build_viewer(records, pdf_map, out_dir: str | Path | None = None) -> Path:
    """Render side-by-side HTML inspector.

    records: list of canonical.json dicts
    pdf_map: dict mapping doc_key -> Path to original PDF
    """
    out = Path(out_dir) if out_dir else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    docs_payload = []

    for rec in records:
        dk = rec["doc_key"]
        pdf_path = Path(pdf_map[dk])
        pg_dir = out / "pages" / dk
        pg_dir.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open(pdf_path)
        for pno in range(1, len(doc) + 1):
            img_path = pg_dir / f"p{pno:03d}.png"
            if not img_path.exists():
                pix = doc[pno - 1].get_pixmap(dpi=THUMB_DPI, alpha=False)
                pix.save(str(img_path))
        doc.close()

        pages_out = []
        nodes_by_page = {}
        for n in rec["nodes"]:
            for p in n["pages"]:
                nodes_by_page.setdefault(p, []).append(n)
        unc_by_page = {}
        for u in rec.get("uncertain_regions", []):
            unc_by_page.setdefault(u["page"], []).append(u)
        unres_by_page = {}
        for ur in rec.get("unresolved_references", []):
            for p in ur["pages"]:
                unres_by_page.setdefault(p, []).append(ur)

        for pm in rec["pages_meta"]:
            pno = pm["page"]
            pnodes = [
                {
                    "id": n["id"], "kind": n["kind"], "label": n["label"],
                    "pages": n["pages"], "method": n["method"],
                    "ocr_confidence": n["ocr_confidence"],
                    "is_meta": bool(n.get("is_metadata_header")),
                    "bbox": n["bbox"],
                    "text": n["text"],
                    "rows": n.get("rows"),
                    "title": n.get("title"),
                }
                for n in nodes_by_page.get(pno, [])
            ]
            pages_out.append({
                "page": pno,
                "width": pm["width"],
                "height": pm["height"],
                "img": f"pages/{dk}/p{pno:03d}.png",
                "method": pm["method"],
                "ocr_needed": pm["ocr_needed"],
                "ocr_ran": pm["ocr_ran"],
                "ocr_confidence": pm["ocr_confidence"],
                "unreadable": pm["unreadable"],
                "nodes": pnodes,
                "uncertain": unc_by_page.get(pno, []),
                "unresolved": unres_by_page.get(pno, []),
            })

        hierarchy = [
            {"id": n["id"], "kind": n["kind"], "label": n["label"] or n["title"][:36], "page": n["pages"][0]}
            for n in rec["nodes"] if n["kind"] in ("heading", "table")
        ]
        docs_payload.append({
            "doc_key": dk,
            "file": rec["file"],
            "pages_count": rec["pages"],
            "ocr_ran_pages": rec["ocr_ran_pages"],
            "unreadable_pages": rec["unreadable_pages"],
            "suppressed_metadata_count": len(rec.get("suppressed_metadata_tables", [])),
            "suppressed_margin_count": rec.get("suppressed_margin_lines_count", 0),
            "unresolved_count": rec.get("unresolved_references_count", 0),
            "external_count": rec.get("external_references_count", 0),
            "warnings": rec.get("warnings", []),
            "edge_counts": rec.get("edge_counts", {}),
            "node_counts": rec.get("node_counts", {}),
            "hierarchy": hierarchy,
            "pages": pages_out,
        })

    data_json = json.dumps(docs_payload).replace("</", "<\\/")
    page_html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuitsAI — Reconstruction Visual Inspector</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:10px;align-items:center;padding:8px 12px;background:#1e293b;border-bottom:1px solid #334155;flex-wrap:wrap}}
header select,header button{{background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:6px;padding:5px 10px;font-size:13px;cursor:pointer}}
header button:hover{{background:#334155}}
.badge{{font-size:11px;padding:2px 6px;border-radius:99px;font-weight:600;display:inline-block;margin-left:4px}}
.b-native{{background:#1e3a5f;color:#93c5fd}}.b-ocr{{background:#3b2f1e;color:#fcd34d}}.b-bad{{background:#5b1f27;color:#fca5a5}}.b-meta{{background:#334155;color:#cbd5e1}}.b-fn{{background:#2e1f47;color:#d8b4fe}}
main{{flex:1;display:grid;grid-template-columns:230px 1fr 1fr;min-height:0}}
aside{{overflow:auto;border-right:1px solid #334155;padding:10px;background:#111827;font-size:12px}}
aside .hi{{padding:4px 6px;border-radius:4px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
aside .hi:hover{{background:#1e293b}}aside .hi-t{{color:#67e8f9}}
.pane{{overflow:auto;padding:12px;border-right:1px solid #334155}}
.canvas-wrap{{position:relative;display:inline-block;max-width:100%;background:#fff;border-radius:4px;box-shadow:0 4px 16px rgba(0,0,0,.4)}}
.canvas-wrap img{{display:block;max-width:100%;height:auto}}
.box{{position:absolute;border:1.5px solid rgba(56,189,248,.55);background:rgba(56,189,248,.06);pointer-events:auto;cursor:pointer}}
.box.tbl{{border-color:rgba(34,211,238,.8);background:rgba(34,211,238,.1)}}
.box.ocr{{border-color:rgba(251,191,36,.8);background:rgba(251,191,36,.1)}}
.box.unc{{border-color:rgba(248,113,113,.95);background:rgba(248,113,113,.16)}}
.box.active{{border-width:2.5px;border-color:#4ade80;background:rgba(74,222,128,.2);z-index:5}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:10px 12px;margin-bottom:10px;font-size:13px;line-height:1.45}}
.card.active{{border-color:#4ade80}}
.card h4{{margin:0 0 6px;font-size:12px;color:#94a3b8;display:flex;align-items:center;flex-wrap:wrap;gap:4px}}
.card pre{{margin:0;white-space:pre-wrap;font-family:inherit;font-size:13px}}
.warn{{background:#451a1f;border:1px solid #991b1b;color:#fecaca;border-radius:6px;padding:8px 10px;margin-bottom:8px;font-size:12px}}
.info{{background:#172554;border:1px solid #1d4ed8;color:#bfdbfe;border-radius:6px;padding:8px 10px;margin-bottom:8px;font-size:12px}}
table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{border:1px solid #475569;padding:4px 6px;text-align:left;vertical-align:top}}th{{background:#0f172a}}
</style></head><body>
<header>
  <strong>SuitsAI Reconstruction Inspector</strong>
  <select id="docSel"></select>
  <button id="prevBtn">← Prev</button>
  <select id="pageSel"></select>
  <button id="nextBtn">Next →</button>
  <span id="metaBar" style="font-size:12px;color:#94a3b8"></span>
</header>
<main>
  <aside><div style="font-weight:600;margin-bottom:6px;color:#cbd5e1">Document Hierarchy</div><div id="hier"></div></aside>
  <section class="pane"><div id="leftMeta" style="font-size:12px;color:#94a3b8;margin-bottom:6px"></div><div id="canvas" class="canvas-wrap"></div></section>
  <section class="pane" id="rightPane"></section>
</main>
<script>
const DOCS = {data_json};
let di = 0, pi = 0, activeId = null;
const docSel = document.getElementById('docSel'), pageSel = document.getElementById('pageSel');
DOCS.forEach((d,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{d.doc_key}} (${{d.pages_count}}p, OCR:${{d.ocr_ran_pages.length}})`; docSel.appendChild(o); }});
function esc(s){{ return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c])); }}
function highlight(id){{
  activeId = id;
  document.querySelectorAll('.box,.card').forEach(el=>el.classList.toggle('active', el.dataset.nid===id));
  const card = document.querySelector(`.card[data-nid="${{id}}"]`);
  if(card) card.scrollIntoView({{block:'nearest'}});
}}
function render(){{
  const d = DOCS[di], p = d.pages[pi];
  pageSel.innerHTML = '';
  d.pages.forEach((pg,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`Page ${{pg.page}}/${{d.pages_count}} (${{pg.method}})`; if(i===pi) o.selected=true; pageSel.appendChild(o); }});
  document.getElementById('metaBar').textContent = `${{d.file}} | Edges: ${{JSON.stringify(d.edge_counts)}} | Dedup meta tables: ${{d.suppressed_metadata_count}} | Margin lines dedup: ${{d.suppressed_margin_count}} | Unresolved refs: ${{d.unresolved_count}} (external: ${{d.external_count}})`;
  const hier = document.getElementById('hier'); hier.innerHTML = '';
  d.hierarchy.forEach(h=>{{
    const div = document.createElement('div');
    div.className = 'hi' + (h.kind==='table'?' hi-t':'');
    div.textContent = `${{h.kind==='table'?'▦':'§'}} p${{h.page}} ${{h.label}}`;
    div.onclick = ()=>{{ pi = h.page - 1; activeId = h.id; render(); }};
    hier.appendChild(div);
  }});
  document.getElementById('leftMeta').innerHTML = `Original p.${{p.page}} (${{p.width}}×${{p.height}} pt) <span class="badge ${{p.method.includes('ocr')?'b-ocr':'b-native'}}">${{esc(p.method)}}</span>${{p.ocr_confidence!=null?`<span class="badge b-ocr">OCR avg ${{(p.ocr_confidence*100).toFixed(1)}}%</span>`:''}}`;
  const cw = document.getElementById('canvas'); cw.innerHTML = `<img src="${{p.img}}" alt="Page ${{p.page}}">`;
  const img = cw.querySelector('img');
  img.onload = ()=>{{
    p.nodes.forEach(n=>{{
      if(!n.bbox) return;
      const [x0,y0,x1,y1] = n.bbox;
      const b = document.createElement('div');
      b.className = 'box' + (n.kind==='table'?' tbl':'') + (n.method==='rapidocr'?' ocr':'');
      b.dataset.nid = n.id;
      b.style.left = (x0/p.width*100)+'%'; b.style.top = (y0/p.height*100)+'%';
      b.style.width = ((x1-x0)/p.width*100)+'%'; b.style.height = ((y1-y0)/p.height*100)+'%';
      b.title = `${{n.id}} (${{n.kind}}, ${{n.method}})`;
      b.onclick = ()=>highlight(n.id);
      cw.appendChild(b);
    }});
    p.uncertain.forEach(u=>{{
      if(!u.bbox) return;
      const [x0,y0,x1,y1] = u.bbox;
      const b = document.createElement('div');
      b.className = 'box unc';
      b.style.left = (x0/p.width*100)+'%'; b.style.top = (y0/p.height*100)+'%';
      b.style.width = ((x1-x0)/p.width*100)+'%'; b.style.height = ((y1-y0)/p.height*100)+'%';
      b.title = `Uncertain: ${{u.reason}} (${{u.confidence??''}})`;
      cw.appendChild(b);
    }});
    if(activeId) highlight(activeId);
  }};
  const rp = document.getElementById('rightPane'); rp.innerHTML = '';
  (d.warnings||[]).forEach(w=>{{
    if(w.severity==='warning'||w.severity==='error') rp.innerHTML += `<div class="warn"><strong>${{esc(w.code)}}:</strong> ${{esc(w.message)}}</div>`;
  }});
  if(p.unreadable) rp.innerHTML += `<div class="warn"><strong>Unreadable / OCR incomplete on p.${{p.page}}</strong></div>`;
  if(p.uncertain.length) rp.innerHTML += `<div class="warn"><strong>${{p.uncertain.length}} low-confidence OCR region(s):</strong> ${{p.uncertain.slice(0,4).map(u=>esc(`${{u.reason}} ${{u.confidence??''}} "${{u.text??''}}"`)).join(' | ')}}</div>`;
  if(p.unresolved.length) rp.innerHTML += `<div class="info"><strong>${{p.unresolved.length}} unresolved ref(s):</strong> ${{p.unresolved.slice(0,6).map(u=>esc(`${{u.ref_text}} (${{u.reason}})`)).join(', ')}}</div>`;
  p.nodes.forEach(n=>{{
    const c = document.createElement('div'); c.className = 'card'; c.dataset.nid = n.id;
    let badges = `<span class="badge ${{n.method.includes('ocr')?'b-ocr':'b-native'}}">${{esc(n.method)}}</span>`;
    if(n.ocr_confidence!=null) badges += `<span class="badge b-ocr">${{(n.ocr_confidence*100).toFixed(1)}}%</span>`;
    if(n.is_meta) badges += `<span class="badge b-meta">metadata (1st kept)</span>`;
    if(n.kind==='footnote') badges += `<span class="badge b-fn">footnote</span>`;
    if(n.pages.length>1) badges += `<span class="badge b-meta">p.${{n.pages[0]}}–${{n.pages[n.pages.length-1]}}</span>`;
    let body = `<pre>${{esc(n.text)}}</pre>`;
    if(n.kind==='table' && n.rows && n.rows.length){{
      body = `<table><thead><tr>${{n.rows[0].map(h=>`<th>${{esc(h)}}</th>`).join('')}}</tr></thead><tbody>${{n.rows.slice(1).map(r=>`<tr>${{r.map(x=>`<td>${{esc(x)}}</td>`).join('')}}</tr>`).join('')}}</tbody></table>`;
    }}
    c.innerHTML = `<h4><strong>${{esc(n.id)}}</strong> · ${{esc(n.kind)}}${{n.label?' · '+esc(n.label):''}} ${{badges}}</h4>${{body}}`;
    c.onclick = ()=>highlight(n.id);
    rp.appendChild(c);
  }});
  if(!p.nodes.length) rp.innerHTML += `<div class="warn">No reconstructed nodes on page ${{p.page}}.</div>`;
}}
docSel.onchange = ()=>{{ di = +docSel.value; pi = 0; activeId = null; render(); }};
pageSel.onchange = ()=>{{ pi = +pageSel.value; activeId = null; render(); }};
document.getElementById('prevBtn').onclick = ()=>{{ if(pi>0){{ pi--; activeId=null; render(); }} }};
document.getElementById('nextBtn').onclick = ()=>{{ if(pi<DOCS[di].pages.length-1){{ pi++; activeId=null; render(); }} }};
document.addEventListener('keydown', e=>{{ if(e.key==='ArrowLeft') document.getElementById('prevBtn').click(); if(e.key==='ArrowRight') document.getElementById('nextBtn').click(); }});
render();
</script></body></html>'''
    out_file = out / "index.html"
    out_file.write_text(page_html, encoding="utf8")
    return out_file
