"""Lightweight local HTML visual report for Phase 32A/32B retrieval inspection (no CDN, no server)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = ROOT / "data" / "phase32b" / "viewer" / "index.html"


def build_impact_viewer(payload: dict, out_path: str | Path | None = None) -> Path:
    """Drill-down viewer: Regulation -> Obligation -> Candidate policies -> Ranked sections -> Expanded evidence."""
    out = Path(out_path) if out_path else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload).replace("</", "<\\/")
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuitsAI Phase 32B — Hierarchical Retrieval Inspector</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:8px;align-items:center;padding:8px 12px;background:#1e293b;border-bottom:1px solid #334155;flex-wrap:wrap}}
header select{{background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:6px;padding:5px 9px;font-size:12.5px}}
.note{{font-size:11px;color:#fbbf24;margin-left:auto}}
main{{flex:1;display:grid;grid-template-columns:280px 1fr 1.2fr;min-height:0}}
.pane{{overflow:auto;padding:12px;border-right:1px solid #334155}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:9px 11px;margin-bottom:8px;font-size:12.5px;line-height:1.45}}
.card.clickable{{cursor:pointer}}.card.clickable:hover{{border-color:#64748b}}
.card.active{{border-color:#38bdf8;background:#172554}}
.card.hit{{border-color:#22c55e;background:#132a20}}
.card.ctx{{border-color:#a78bfa;background:#1f1933}}
.card.rec{{border-color:#f59e0b;background:#2b2112}}
.badge{{font-size:10.5px;padding:2px 6px;border-radius:99px;font-weight:600;display:inline-block;margin:1px 3px 1px 0;background:#334155;color:#e2e8f0}}
.b-hit{{background:#14532d;color:#86efac}}.b-inst{{background:#1e3a5f;color:#93c5fd}}.b-warn{{background:#451a1f;color:#fca5a5}}.b-ctx{{background:#2e1f47;color:#d8b4fe}}.b-fam{{background:#3f3f46;color:#fde68a}}.b-rec{{background:#78350f;color:#fcd34d}}
details{{margin-top:5px}}summary{{cursor:pointer;color:#93c5fd;font-size:11.5px}}
pre{{white-space:pre-wrap;font-family:inherit;font-size:12px;margin:5px 0 0;color:#cbd5e1}}
h3{{margin:4px 0 8px;font-size:13px;color:#94a3b8;text-transform:uppercase;letter-spacing:.03em}}
.small{{font-size:11.5px;color:#94a3b8}}
.warnbox{{background:#451a1f;border:1px solid #991b1b;color:#fecaca;border-radius:6px;padding:7px 9px;margin-bottom:8px;font-size:11.5px}}
</style></head><body>
<header>
  <strong>Phase 32B Hierarchical Retrieval</strong>
  <select id="regSel"></select>
  <select id="methodSel"></select>
  <span class="note">Candidates only — NOT compliance gaps or legal applicability verdicts</span>
</header>
<main>
  <section class="pane" id="col1"></section>
  <section class="pane" id="col2"></section>
  <section class="pane" id="col3"></section>
</main>
<script>
const DATA = {data_json};
let ri = 0, ci = 0;
const regSel = document.getElementById('regSel'), methodSel = document.getElementById('methodSel');
DATA.regulations.forEach((r,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{r.doc_key}} — ${{r.title.slice(0,48)}}`; regSel.appendChild(o); }});
DATA.methods.forEach(m=>{{ const o=document.createElement('option'); o.value=m; o.textContent=m; if(m==='two_stage_global_recovery') o.selected=true; methodSel.appendChild(o); }});
function esc(s){{ return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c])); }}
function render(){{
  const reg = DATA.regulations[ri], m = methodSel.value;
  const cl = reg.clauses[ci] || reg.clauses[0];
  const relPols = new Set(reg.relevant_policies || []);
  const targetSecs = new Set(cl.relevant_sections || []);

  // Column 1: Regulation -> Obligations
  document.getElementById('col1').innerHTML = `<h3>Regulation</h3>
    <div class="card"><strong>${{esc(reg.doc_key)}}</strong><div class="small">${{esc(reg.title)}}</div>
    <div class="small" style="margin-top:4px">Provisional relevant: ${{esc((reg.relevant_policies||[]).join(', '))}}</div></div>
    <h3>Obligations (${{reg.clauses.length}})</h3>` +
    reg.clauses.map((c,idx)=>`<div class="card clickable ${{idx===ci?'active':''}}" data-ci="${{idx}}">
      <strong>${{esc(c.node_id)}}</strong><div class="small">${{esc(c.topic)}}</div></div>`).join('');
  document.querySelectorAll('#col1 [data-ci]').forEach(el=>{{ el.onclick=()=>{{ ci=+el.dataset.ci; render(); }}; }});

  // Column 2: Candidate Policies + Obligation Text
  const pol = reg.policy_results[m] || {{candidates:[]}};
  let c2 = `<h3>Selected Obligation</h3>
    <div class="card active"><strong>${{esc(cl.node_id)}} — ${{esc(cl.topic)}}</strong>
    <pre>${{esc(cl.text)}}</pre>
    <div class="small" style="margin-top:5px">Provisional target sections: ${{esc((cl.relevant_sections||[]).join(', '))}}</div></div>
    <h3>Candidate Policies (${{esc(m)}})</h3>`;
  (pol.candidates||[]).slice(0,8).forEach(p=>{{
    const isHit = relPols.has(p.doc_key);
    const sibs = (p.version_group_siblings||[]).length ? `<span class="badge b-fam">version sibling: ${{esc(p.version_group_siblings.join(','))}}</span>` : '';
    const warns = (p.warnings||[]).map(w=>`<span class="badge b-warn">${{esc(w)}}</span>`).join('');
    c2 += `<div class="card ${{isHit?'hit':''}}">
      <strong>#${{p.rank}} ${{esc(p.doc_key)}}</strong>
      ${{isHit?'<span class="badge b-hit">provisional match</span>':''}}
      <span class="badge b-inst">${{esc(p.institution)}}</span>${{sibs}}${{warns}}
      <div class="small">${{esc(p.title)}} · ${{p.pages}}p · v:${{esc(p.version||'unknown')}} · date:${{esc(p.publication_date||'unknown')}}</div>
      <div class="small">Why: ${{esc((p.stage1_reasons||p.retrieval_reasons||[]).join(' | '))}}</div>
    </div>`;
  }});
  document.getElementById('col2').innerHTML = c2;

  // Column 3: Direct Ranked Sections + Separate Expanded Context
  const sres = cl.section_results[m] || {{candidates:[], expanded_context:[], token_estimate:{{}}}};
  const te = sres.token_estimate || {{}};
  let c3 = `<h3>Direct Ranked Sections (${{(sres.candidates||[]).length}}) <span class="badge">direct≈${{te.direct_tokens??'?'}} tok · ctx≈${{te.expanded_tokens??0}} tok</span></h3>`;
  (sres.missing_or_unresolved_evidence||[]).forEach(msg=>{{ c3 += `<div class="warnbox">${{esc(msg)}}</div>`; }});
  (sres.candidates||[]).forEach(s=>{{
    const isHit = targetSecs.has(s.node_id);
    const isRec = (s.retrieval_stage||'').includes('global_recovery');
    const warns = (s.doc_warnings||[]).includes('scanned_tables_not_extracted') ? '<span class="badge b-warn">scanned</span>' : '';
    c3 += `<div class="card ${{isHit?'hit':(isRec?'rec':'')}}">
      <strong>#${{s.rank}} ${{esc(s.node_id)}}</strong> (p.${{esc((s.pages||[]).join('-'))}})
      ${{isHit?'<span class="badge b-hit">target section</span>':''}}
      ${{isRec?'<span class="badge b-rec">global recovery</span>':''}}
      <span class="badge b-inst">${{esc(s.institution)}}</span>${{warns}}
      <div class="small">${{esc(s.doc_title)}} · Why: ${{esc((s.retrieval_reasons||[]).join(' | '))}}</div>
      <details><summary>Expand direct evidence (${{esc(s.extraction_method)}})</summary><pre>${{esc(s.text)}}</pre></details>
    </div>`;
  }});
  const exp = sres.expanded_context || [];
  c3 += `<h3>Expanded Structural Context — Separate from Ranking (${{exp.length}})</h3>`;
  if(!exp.length) c3 += `<div class="small">None for method <code>${{esc(m)}}</code>.</div>`;
  exp.forEach(x=>{{
    const isHit = targetSecs.has(x.node_id);
    c3 += `<div class="card ${{isHit?'hit':'ctx'}}">
      <strong>${{esc(x.node_id)}}</strong> (p.${{esc((x.pages||[]).join('-'))}})
      <span class="badge b-ctx">${{esc(x.relation)}}</span>
      <span class="badge">for ${{esc(x.context_for_node_id)}}</span>
      ${{isHit?'<span class="badge b-hit">target recovered via context</span>':''}}
      ${{x.continues_across_pages?'<span class="badge b-fam">cross-page</span>':''}}
      <details><summary>Expand context evidence</summary><pre>${{esc(x.text)}}</pre></details>
    </div>`;
  }});
  document.getElementById('col3').innerHTML = c3;
}}
regSel.onchange = ()=>{{ ri=+regSel.value; ci=0; render(); }};
methodSel.onchange = render;
render();
</script></body></html>'''
    out.write_text(html, encoding="utf-8")
    return out
