"""Lightweight local HTML visual inspector for Phase 33A LLM-assisted discovery (no CDN, no server)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = ROOT / "data" / "phase33a" / "viewer" / "index.html"


def build_discovery_viewer(payload: dict, out_path: str | Path | None = None) -> Path:
    """Drill-down: Provision -> Interpreted obligations -> Queries -> Candidate policies -> Retrieved -> Selected -> Gaps."""
    out = Path(out_path) if out_path else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload).replace("</", "<\\/")
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuitsAI Phase 33A — LLM-Assisted Evidence Discovery</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:8px;align-items:center;padding:8px 12px;background:#1e293b;border-bottom:1px solid #334155;flex-wrap:wrap}}
header select{{background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:6px;padding:5px 9px;font-size:12.5px}}
.note{{font-size:11px;color:#fbbf24;margin-left:auto}}
main{{flex:1;display:grid;grid-template-columns:1fr 1fr 1.25fr;min-height:0}}
.pane{{overflow:auto;padding:12px;border-right:1px solid #334155}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:9px 11px;margin-bottom:8px;font-size:12.5px;line-height:1.42}}
.sel{{border-color:#22c55e;background:#132a20}}.pot{{border-color:#f59e0b;background:#2b2112}}.irr{{opacity:.62}}
.badge{{font-size:10.5px;padding:2px 6px;border-radius:99px;font-weight:600;display:inline-block;margin:1px 3px 1px 0;background:#334155;color:#e2e8f0}}
.b-hit{{background:#14532d;color:#86efac}}.b-dir{{background:#1e3a5f;color:#93c5fd}}.b-pot{{background:#78350f;color:#fcd34d}}.b-gap{{background:#451a1f;color:#fca5a5}}
h3{{margin:4px 0 8px;font-size:12.5px;color:#94a3b8;text-transform:uppercase;letter-spacing:.03em}}
.small{{font-size:11.5px;color:#94a3b8}}
pre{{white-space:pre-wrap;font-family:inherit;font-size:12px;margin:4px 0 0;color:#cbd5e1}}
</style></head><body>
<header>
  <strong>Phase 33A Evidence Discovery Inspector</strong>
  <select id="provSel"></select>
  <select id="modelSel"></select>
  <select id="polSel"></select>
  <span class="note">Relevance selection only — NO compliance verdicts or amendments</span>
</header>
<main>
  <section class="pane" id="c1"></section>
  <section class="pane" id="c2"></section>
  <section class="pane" id="c3"></section>
</main>
<script>
const DATA = {data_json};
const provSel = document.getElementById('provSel');
const modelSel = document.getElementById('modelSel');
const polSel = document.getElementById('polSel');
DATA.cases.forEach((c,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{c.query_node_id}} — ${{c.topic.slice(0,45)}}`; provSel.appendChild(o); }});
DATA.models.forEach(m=>{{ const o=document.createElement('option'); o.value=m; o.textContent=m; modelSel.appendChild(o); }});
function esc(s){{ return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c])); }}
function populatePolicies(){{
  const c = DATA.cases[+provSel.value];
  const m = modelSel.value;
  const pols = ((c.by_model[m]||{{}}).policies) || [];
  polSel.innerHTML = '';
  pols.forEach((p,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{p.policy_key}}${{p.is_relevant_policy?' *':''}}`; polSel.appendChild(o); }});
}}
function render(){{
  const c = DATA.cases[+provSel.value];
  const m = modelSel.value;
  const bm = c.by_model[m];
  if(!bm || !bm.policies || !bm.policies.length){{
    document.getElementById('c1').innerHTML='<div class="card">No data for this model/case.</div>';
    document.getElementById('c2').innerHTML=''; document.getElementById('c3').innerHTML=''; return;
  }}
  const p = bm.policies[+polSel.value] || bm.policies[0];
  const targets = new Set(c.target_sections||[]);
  const interp = bm.interpretation || {{}};
  document.getElementById('c1').innerHTML = `<h3>Regulatory Provision</h3>
    <div class="card"><strong>${{esc(c.query_node_id)}}</strong> <span class="badge">${{esc(c.topic)}}</span>
    <pre>${{esc(c.query_text)}}</pre></div>
    <h3>Interpreted Obligations (${{(interp.obligations||[]).length}})</h3>` +
    (interp.obligations||[]).map(o=>`<div class="card">
      <strong>${{esc(o.duty_id)}}</strong> <span class="badge b-dir">${{esc(o.action_type)}}</span>
      <div class="small"><b>Actor:</b> ${{esc(o.responsible_actor)}} | <b>Trigger:</b> ${{esc(o.triggering_event)}}</div>
      <div class="small"><b>Action:</b> ${{esc(o.action_summary)}}</div>
      <div class="small"><b>Deadlines:</b> ${{esc((o.deadlines||[]).join('; ')||'none')}} | <b>Amounts:</b> ${{esc((o.amounts||[]).join('; ')||'none')}}</div>
      <div class="small"><b>Exceptions:</b> ${{esc((o.exceptions||[]).join('; ')||'none')}}</div>
      <div class="small"><b>Spans:</b> ${{esc((o.source_span_ids||[]).join(', '))}}</div>
    </div>`).join('') +
    `<h3>Search Queries</h3><div class="card">${{(interp.all_queries||[]).map(q=>`<span class="badge">${{esc(q)}}</span>`).join('')}}</div>`;

  const assessE = p.assess_e || p.assess_d || {{assessments:[], missing_evidence:[]}};
  const aMap = Object.fromEntries((assessE.assessments||[]).map(a=>[a.evidence_id, a]));
  document.getElementById('c2').innerHTML = `<h3>Candidate Policy</h3>
    <div class="card"><strong>${{esc(p.policy_key)}}</strong> ${{p.is_relevant_policy?'<span class="badge b-hit">provisional relevant</span>':''}}
    <div class="small">Institution: ${{esc(p.institution)}} · v:${{esc(p.version||'unknown')}}</div>
    <div class="small">Follow-up query (E): <code>${{esc((p.assess_d||{{}}).followup_query||'none')}}</code></div></div>
    <h3>Retrieved Evidence (${{(p.retrieved_ids||[]).length}})</h3>` +
    (p.retrieved_items||[]).map(it=>{{
      const a = aMap[it.node_id];
      const cls = a ? (a.label==='directly_relevant'||a.label==='supporting_context'?'sel':(a.label==='potentially_relevant'?'pot':'irr')) : '';
      return `<div class="card ${{cls}}"><strong>${{esc(it.node_id)}}</strong> (p.${{esc((it.pages||[]).join('-'))}})
        ${{targets.has(it.node_id)?'<span class="badge b-hit">frozen target</span>':''}}
        <span class="badge">${{esc(it.role)}}</span>
        ${{a?`<span class="badge b-dir">${{esc(a.label)}}</span>`:''}}
        <div class="small">Sources: ${{esc((it.sources||[]).join(' | '))}}</div>
        ${{a?`<div class="small"><b>Why:</b> ${{esc(a.explanation)}}</div>`:''}}
        <details><summary>Evidence text</summary><pre>${{esc(it.text)}}</pre></details>
      </div>`;
    }}).join('');

  const gaps = (assessE.missing_evidence||[]);
  document.getElementById('c3').innerHTML = `<h3>Selected Evidence (E)</h3>
    <div class="card"><strong>Selected (${{(assessE.selected_ids||[]).length}}):</strong> ${{esc((assessE.selected_ids||[]).join(', ')||'none')}}</div>
    <div class="card"><strong>Potential (${{(assessE.potential_ids||[]).length}}):</strong> ${{esc((assessE.potential_ids||[]).join(', ')||'none')}}</div>
    <div class="card"><strong>Irrelevant (${{(assessE.irrelevant_ids||[]).length}}):</strong> ${{esc((assessE.irrelevant_ids||[]).join(', ')||'none')}}</div>
    <div class="card"><strong>Unsupported IDs dropped:</strong> ${{esc(assessE.unsupported_evidence_selections||0)}}</div>
    <h3>Remaining Evidence Gaps</h3>` +
    (gaps.length ? gaps.map(g=>`<div class="card"><span class="badge b-gap">gap</span> ${{esc(g)}}</div>`).join('') : '<div class="card small">None reported.</div>');
}}
provSel.onchange = ()=>{{ populatePolicies(); render(); }};
modelSel.onchange = ()=>{{ populatePolicies(); render(); }};
polSel.onchange = render;
populatePolicies();
render();
</script></body></html>'''
    out.write_text(html, encoding="utf-8")
    return out
