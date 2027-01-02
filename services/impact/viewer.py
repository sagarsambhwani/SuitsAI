"""Lightweight local HTML visual report for Phase 32A impact discovery (no CDN, no server)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = ROOT / "data" / "phase32a" / "viewer" / "index.html"


def build_impact_viewer(payload: dict, out_path: str | Path | None = None) -> Path:
    """Render side-by-side regulation (left) vs ranked policy candidates (right)."""
    out = Path(out_path) if out_path else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload).replace("</", "<\\/")
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuitsAI Phase 32A — Multi-Policy Impact Discovery Inspector</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:10px;align-items:center;padding:8px 12px;background:#1e293b;border-bottom:1px solid #334155;flex-wrap:wrap}}
header select{{background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:6px;padding:5px 10px;font-size:13px}}
.note{{font-size:11px;color:#fbbf24;margin-left:auto}}
main{{flex:1;display:grid;grid-template-columns:1fr 1.35fr;min-height:0}}
.pane{{overflow:auto;padding:12px;border-right:1px solid #334155}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:10px 12px;margin-bottom:10px;font-size:13px;line-height:1.45}}
.card.hit{{border-color:#22c55e;background:#132a20}}
.card.exp{{border-color:#a78bfa}}
.badge{{font-size:11px;padding:2px 6px;border-radius:99px;font-weight:600;display:inline-block;margin-left:4px;background:#334155;color:#e2e8f0}}
.b-hit{{background:#14532d;color:#86efac}}.b-inst{{background:#1e3a5f;color:#93c5fd}}.b-warn{{background:#451a1f;color:#fca5a5}}.b-exp{{background:#2e1f47;color:#d8b4fe}}
details{{margin-top:6px}}summary{{cursor:pointer;color:#93c5fd;font-size:12px}}
pre{{white-space:pre-wrap;font-family:inherit;font-size:12.5px;margin:6px 0 0;color:#cbd5e1}}
h3{{margin:6px 0 10px;font-size:14px;color:#cbd5e1}}
.small{{font-size:12px;color:#94a3b8}}
</style></head><body>
<header>
  <strong>Phase 32A Impact Discovery Inspector</strong>
  <select id="regSel"></select>
  <select id="methodSel"></select>
  <span class="note">Retrieval candidates only — NOT compliance gaps or legal applicability verdicts</span>
</header>
<main>
  <section class="pane" id="leftPane"></section>
  <section class="pane" id="rightPane"></section>
</main>
<script>
const DATA = {data_json};
const regSel = document.getElementById('regSel');
const methodSel = document.getElementById('methodSel');
DATA.regulations.forEach((r,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{r.doc_key}} — ${{r.title.slice(0,55)}}`; regSel.appendChild(o); }});
DATA.methods.forEach(m=>{{ const o=document.createElement('option'); o.value=m; o.textContent=m; if(m==='hybrid_graph') o.selected=true; methodSel.appendChild(o); }});
function esc(s){{ return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c])); }}
function render(){{
  const reg = DATA.regulations[+regSel.value];
  const m = methodSel.value;
  const lp = document.getElementById('leftPane');
  const rp = document.getElementById('rightPane');
  const relSet = new Set(reg.relevant_policies || []);
  lp.innerHTML = `<h3>Regulation: ${{esc(reg.doc_key)}}</h3>
    <div class="card"><strong>${{esc(reg.title)}}</strong><div class="small" style="margin-top:4px">Provisional relevant policies: ${{esc((reg.relevant_policies||[]).join(', '))}}</div></div>
    <h3>Evaluated Obligations (click a clause below to inspect right)</h3>` +
    reg.clauses.map((c,ci)=>`<div class="card"><strong>${{esc(c.node_id)}}</strong> <span class="badge">${{esc(c.topic)}}</span>
      <details ${{ci===0?'open':''}}><summary>Original clause text</summary><pre>${{esc(c.text)}}</pre></details>
      <div class="small" style="margin-top:6px">Provisional target sections: ${{esc((c.relevant_sections||[]).join(', '))}}</div>
    </div>`).join('');

  const pol = reg.policy_results[m];
  let html = `<h3>Ranked Policies (${{esc(m)}}, catalogue=${{pol.catalogue_size}})</h3>`;
  pol.candidates.slice(0,8).forEach(p=>{{
    const isHit = relSet.has(p.doc_key);
    const warns = (p.warnings||[]).map(w=>`<span class="badge b-warn">${{esc(w)}}</span>`).join('');
    html += `<div class="card ${{isHit?'hit':''}}">
      <strong>#${{p.rank}} ${{esc(p.doc_key)}}</strong>
      ${{isHit?'<span class="badge b-hit">provisional match</span>':''}}
      <span class="badge b-inst">${{esc(p.institution)}}</span>${{warns}}
      <div class="small">${{esc(p.title)}} · ${{p.pages}}p · OCR:${{p.ocr_ran_pages}} · score=${{p.score}}</div>
      <div class="small">Why: ${{esc((p.retrieval_reasons||[]).join(' | '))}}</div>
    </div>`;
  }});
  html += `<h3>Clause → Policy Sections (${{esc(m)}})</h3>`;
  reg.clauses.forEach(c=>{{
    const hitSet = new Set(c.relevant_sections || []);
    const res = c.section_results[m];
    html += `<div class="card"><strong>${{esc(c.node_id)}} — ${{esc(c.topic)}}</strong>`;
    res.candidates.slice(0,5).forEach(s=>{{
      const isHit = hitSet.has(s.node_id);
      const isExp = (s.retrieval_reasons||[]).some(r=>r.startsWith('structural_expansion'));
      const warn = (s.doc_warnings||[]).includes('scanned_tables_not_extracted') ? '<span class="badge b-warn">scanned</span>' : '';
      html += `<div class="card ${{isHit?'hit':(isExp?'exp':'')}}" style="margin:6px 0">
        <strong>#${{s.rank}} ${{esc(s.node_id)}}</strong> (p.${{esc(s.pages.join('-'))}})
        ${{isHit?'<span class="badge b-hit">target section</span>':''}}
        ${{isExp?'<span class="badge b-exp">expanded</span>':''}}
        <span class="badge b-inst">${{esc(s.institution)}}</span>${{warn}}
        <div class="small">Why: ${{esc((s.retrieval_reasons||[]).join(' | '))}} | score=${{s.score}}</div>
        <details><summary>Expand evidence (${{esc(s.extraction_method)}})</summary><pre>${{esc(s.text)}}</pre></details>
      </div>`;
    }});
    html += `</div>`;
  }});
  rp.innerHTML = html;
}}
regSel.onchange = render;
methodSel.onchange = render;
render();
</script></body></html>'''
    out.write_text(html, encoding="utf-8")
    return out
