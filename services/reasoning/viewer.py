"""Lightweight local HTML visual inspector for Phase 33B compliance reasoning (no CDN, no server)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = ROOT / "data" / "phase33b" / "viewer" / "index.html"


def build_reasoning_viewer(payload: dict, out_path: str | Path | None = None) -> Path:
    """Show Obligation -> Policy evidence -> Comparison -> Verdict -> Proposed amendment -> Verification flags."""
    out = Path(out_path) if out_path else DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload).replace("</", "<\\/")
    html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuitsAI Phase 33B — Compliance Reasoning Inspector</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;height:100vh;display:flex;flex-direction:column}}
header{{display:flex;gap:8px;align-items:center;padding:8px 12px;background:#1e293b;border-bottom:1px solid #334155;flex-wrap:wrap}}
header select{{background:#0f172a;color:#e2e8f0;border:1px solid #475569;border-radius:6px;padding:5px 9px;font-size:12.5px}}
.note{{font-size:11px;color:#fbbf24;margin-left:auto}}
main{{flex:1;display:grid;grid-template-columns:1fr 1.25fr 1fr;min-height:0}}
.pane{{overflow:auto;padding:12px;border-right:1px solid #334155}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:9px 11px;margin-bottom:8px;font-size:12.5px;line-height:1.42}}
.gap{{border-color:#ef4444;background:#2d1519}}.aligned{{border-color:#22c55e;background:#132a20}}.insuff{{border-color:#f59e0b;background:#2b2112}}
.badge{{font-size:10.5px;padding:2px 6px;border-radius:99px;font-weight:600;display:inline-block;margin:1px 3px 1px 0;background:#334155;color:#e2e8f0}}
.b-ok{{background:#14532d;color:#86efac}}.b-bad{{background:#7f1d1d;color:#fecaca}}.b-warn{{background:#78350f;color:#fcd34d}}
table{{border-collapse:collapse;width:100%;font-size:11.5px;margin-top:6px}}th,td{{border:1px solid #475569;padding:3px 5px;vertical-align:top;text-align:left}}th{{background:#0f172a}}
h3{{margin:4px 0 8px;font-size:12px;color:#94a3b8;text-transform:uppercase;letter-spacing:.03em}}
.small{{font-size:11.5px;color:#94a3b8}}
pre{{white-space:pre-wrap;font-family:inherit;font-size:12px;margin:4px 0 0;color:#cbd5e1}}
</style></head><body>
<header>
  <strong>Phase 33B Reasoning Inspector</strong>
  <select id="pairSel"></select>
  <select id="modelSel"></select>
  <select id="condSel"></select>
  <span class="note">Provisional labels · No independent LLM evaluator yet (Phase 34)</span>
</header>
<main>
  <section class="pane" id="c1"></section>
  <section class="pane" id="c2"></section>
  <section class="pane" id="c3"></section>
</main>
<script>
const DATA = {data_json};
const pairSel=document.getElementById('pairSel'), modelSel=document.getElementById('modelSel'), condSel=document.getElementById('condSel');
DATA.pairs.forEach((p,i)=>{{ const o=document.createElement('option'); o.value=i; o.textContent=`${{p.pair_id}}: ${{p.query_node_id}} vs ${{p.policy_key}} (exp:${{p.expected_verdict}})`; pairSel.appendChild(o); }});
DATA.models.forEach(m=>{{ const o=document.createElement('option'); o.value=m; o.textContent=m; modelSel.appendChild(o); }});
['A_retrieved_33a','B_oracle_diagnostic'].forEach(c=>{{ const o=document.createElement('option'); o.value=c; o.textContent=c; condSel.appendChild(o); }});
function esc(s){{ return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c])); }}
function render(){{
  const p = DATA.pairs[+pairSel.value], m = modelSel.value, cond = condSel.value;
  const run = ((p.results[m]||{{}})[cond]) || null;
  document.getElementById('c1').innerHTML = `<h3>Regulatory Obligation</h3>
    <div class="card"><strong>${{esc(p.query_node_id)}}</strong> <span class="badge">expected: ${{esc(p.expected_verdict)}}</span>
    <div class="small" style="margin:4px 0">${{esc(p.basis)}}</div>
    <pre>${{esc(p.reg_text)}}</pre></div>
    <h3>Policy Evidence (${{esc(cond)}})</h3>` +
    (run ? (run.findings||[]).flatMap(f=>f.resolved_policy_quotes||[]).slice(0,6).map(q=>`<div class="card"><strong>${{esc(q.id)}}</strong> (p.${{esc((q.pages||[]).join('-'))}})<pre>${{esc(q.quote)}}</pre></div>`).join('') : '<div class="card small">Not run for this model/condition.</div>');

  if(!run){{
    document.getElementById('c2').innerHTML='<div class="card">Not evaluated for this selection.</div>';
    document.getElementById('c3').innerHTML=''; return;
  }}
  const match = run.pair_verdict === p.expected_verdict;
  let c2 = `<h3>Structured Comparison & Verdict</h3>
    <div class="card ${{run.pair_verdict==='gap'?'gap':(run.pair_verdict==='aligned'?'aligned':'insuff')}}">
      <strong>Pair verdict: ${{esc(run.pair_verdict)}}</strong>
      <span class="badge ${{match?'b-ok':'b-bad'}}">${{match?'matches expected':'differs from '+p.expected_verdict}}</span>
    </div>`;
  (run.findings||[]).forEach((f,idx)=>{{
    const rows = Object.entries(f.comparison||{{}}).map(([k,v])=>`<tr><td>${{esc(k)}}</td><td>${{esc(v.reg)}}</td><td>${{esc(v.policy)}}</td><td>${{esc(v.status)}}</td></tr>`).join('');
    c2 += `<div class="card"><strong>Finding #${{idx+1}}: ${{esc(f.verdict)}}</strong> <span class="badge">${{esc(f.applicability_status)}}</span>
      <div class="small"><b>Duty:</b> ${{esc(f.duty_summary)}}</div>
      <div class="small"><b>Why:</b> ${{esc(f.explanation)}}</div>
      <table><thead><tr><th>Field</th><th>Reg</th><th>Policy</th><th>Status</th></tr></thead><tbody>${{rows}}</tbody></table>
    </div>`;
  }});
  document.getElementById('c2').innerHTML = c2;

  let c3 = `<h3>Proposed Amendments & Verification Flags</h3>`;
  (run.findings||[]).forEach((f,idx)=>{{
    if(f.proposed_amendment){{
      const a = f.proposed_amendment;
      c3 += `<div class="card"><strong>Amendment #${{idx+1}}</strong>
        <div class="small"><b>Discrepancy:</b> ${{esc(a.discrepancy_explanation)}}</div>
        <pre><b>Proposed wording:</b>\\n${{esc(a.proposed_wording)}}</pre>
        <div class="small"><b>Qualifications:</b> ${{esc((a.qualifications_exceptions||[]).join('; ')||'none')}}</div>
      </div>`;
    }}
    const fls = f.verification_flags||[];
    c3 += `<div class="card"><strong>Verification #${{idx+1}}</strong> <span class="badge ${{f.needs_human_review?'b-warn':'b-ok'}}">${{f.needs_human_review?'review':'clean'}}</span>` +
      (fls.length ? fls.map(fl=>`<div class="small"><span class="badge ${{fl.severity==='critical'?'b-bad':'b-warn'}}">${{esc(fl.code)}}</span> ${{esc(fl.detail)}}</div>`).join('') : '<div class="small">No flags.</div>') +
      `</div>`;
  }});
  document.getElementById('c3').innerHTML = c3;
}}
pairSel.onchange = render; modelSel.onchange = render; condSel.onchange = render;
render();
</script></body></html>'''
    out.write_text(html, encoding="utf-8")
    return out
