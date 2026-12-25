"use strict";
// Local, versioned analysis adapter. Document IDs never come from the URL.
const picked={rule:new Set(["rbi-atm","rbi-liability"]),bank:new Set(["union","indusind"])};
const types={possible_gap:"gap",insufficient:"missing",bounds_consistent:"match"};
const layout=document.querySelector(".layout"), nav=document.querySelector("nav");
let documents, records, current=[], playing=false, replayId=0;
const safe=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
function sourceLink(id,page){
  const doc=documents[id];
  return `<p><a href="${doc.url}${page?"#page="+page:""}" target="_blank" rel="noopener noreferrer">Open original PDF ↗</a></p>`;
}
function preview(id){
  const doc=documents[id], isRule=doc.role==="rule";
  const excerpts=new Map();
  for(const r of records){
    if(r.synthetic || (isRule?r.source:r.bank)!==id) continue;
    const text=isRule?r.rule:r.policy;
    if(text) excerpts.set(text,r.pages[isRule?0:1]);
  }
  modal(doc.title,`<p class="muted">${doc.description} · Historical snapshot</p>`+
    [...excerpts].map(([text,p])=>`<p><b>Page ${p}</b></p><p>${quote(text)}</p>`).join("")+
    sourceLink(id,excerpts.values().next().value));
}
function choose(role){
  const ids=Object.keys(documents).filter(id=>documents[id].role===role && !picked[role].has(id));
  modal(role==="rule"?"Add regulation":"Add bank policy",ids.map(id=>`
    <button class="option" data-pick="${id}"><span>${documents[id].title}<small>${documents[id].description}</small></span>＋</button>`).join(""));
  $("body").querySelectorAll("[data-pick]").forEach(b=>b.onclick=()=>{
    picked[role].add(b.dataset.pick);$("modal").close();build();
  });
}
function build(){
  for(const role of ["rule","bank"]){
    const ids=[...picked[role]], regulation=role==="rule";
    const full=ids.length===Object.values(documents).filter(d=>d.role===role).length;
    $(role).innerHTML=`<h2>${regulation?"Regulations":"Bank policies"} <span>${ids.length}</span></h2>`+
      ids.map(id=>`<article class="doc" id="doc-${id}">
        <button class="preview" data-id="${id}" title="Preview excerpt">
          <span class="paper">${icon(regulation?"book":"file",23)}</span>
          <span>${documents[id].title}<small>${documents[id].description}</small></span>
        </button>
        <button class="remove" data-remove="${id}" aria-label="Remove ${documents[id].title}">${icon("close",15)}</button>
      </article>`).join("")+
      `<button class="add" ${full?"disabled":""}>${full?"All documents selected":"＋ Add "+(regulation?"regulation":"bank policy")}</button>`;
    $(role).querySelector(".add").onclick=()=>choose(role);
    $(role).querySelectorAll(".preview").forEach(b=>b.onclick=()=>preview(b.dataset.id));
    $(role).querySelectorAll(".remove").forEach(b=>b.onclick=()=>{
      picked[role].delete(b.dataset.remove);build();$(role).querySelector(".add").focus();
    });
  }
  const matches=records.filter(r=>picked.rule.has(r.source)&&picked.bank.has(r.bank));
  const simulations=matches.some(r=>r.synthetic);
  $("scenario").hidden=!simulations;
  current=matches.filter(r=>!r.synthetic||$("simulate").checked);
  const used=new Set(current.map(r=>r.source+"/"+r.bank)).size;
  const total=picked.rule.size*picked.bank.size;
  $("coverage").textContent=!total?"Choose at least one regulation and one policy.":
    !used?"No recorded analysis for these pairs. Try matching documents from the same country.":
    `${used} of ${total} document pairs available${used<total?" · Unavailable pairs will be skipped":""}`;
  $("run").disabled=!used;
  draw();
}
function draw(){
  if(!records || $("workspace").hidden) return;
  const origin=$("canvas").getBoundingClientRect();
  const center=$("hub").getBoundingClientRect();
  const x=center.left+center.width/2-origin.left,y=center.top+center.height/2-origin.top;
  const connected=new Set(current.flatMap(r=>[r.source,r.bank]));
  let lines="";
  for(const role of ["rule","bank"]){
    for(const id of picked[role]){
      const card=$("doc-"+id);
      if(!card) continue;
      const active=connected.has(id);
      card.classList.toggle("unpaired",!active);
      card.title=active?"":"No recorded comparison in this selection";
      if(!active) continue;
      const box=card.getBoundingClientRect();
      const a=(role==="rule"?box.right:box.left)-origin.left,b=box.top+box.height/2-origin.top;
      const m=(a+x)/2;
      lines+=`<path d="M${a} ${b} C${m} ${b},${m} ${y},${x} ${y}"/><circle cx="${a}" cy="${b}" r="4"/>`;
    }
  }
  $("edges").innerHTML=lines;
}
function present(r){
  const doc=documents[r.source],bank=documents[r.bank];
  const simulated=r.synthetic;
  const area=simulated?"Simulation · "+doc.title:bank.title;
  const money=r.unit==="₹/day";
  const difference=r.values?r.values[1]-r.values[0]:0;
  return {...r,area,name:r.title,type:types[r.status],icon:simulated?"edit":r.source==="rbi-atm"?"atm":"file",
    refs:[doc.title+" · p. "+r.pages[0],simulated?"View test clause":bank.title+(r.pages[1]?" · p. "+r.pages[1]:" · No match")],
    policy:r.policy||"No corresponding passage was retrieved in this run.",
    metric:money?"Daily compensation":"ATM reversal deadline",
    delta:!difference?"Same stated limit":money?"₹"+Math.abs(difference)+" less per day":difference+" days longer",
    scope:simulated?"This is an altered test clause based on a public excerpt. It does not describe the bank’s policy.":
      doc.title+" compared with "+bank.title+". Historical excerpts only. Check current versions, eligibility and exclusions."};
}
function finish(){
  if(!playing) return;
  playing=false;
  findings=current.map(present).sort((a,b)=>["gap","missing","match"].indexOf(a.type)-["gap","missing","match"].indexOf(b.type));
  decisions.clear();filter="All";
  $("workspace").hidden=true;
  layout.hidden=nav.hidden=false;
  const counts=["gap","missing","match"].map(t=>{
    const count=findings.filter(f=>f.type===t).length;
    const label={gap:count===1?"possible gap":"possible gaps",missing:"unresolved",match:count===1?"limit match":"limit matches"};
    return `<span class="status ${t}">${count} ${label[t]}</span>`;
  });
  $("totals").innerHTML=counts.join("")+`<small>${findings.filter(f=>f.synthetic).length} simulated · ${findings.filter(f=>!f.synthetic).length} original</small>`;
  show(0);
}
async function run(){
  if(playing||!current.length||$("workspace").hidden) return;
  const id=++replayId;
  playing=true;
  $("canvas").inert=true;
  $("setup").hidden=true;
  $("playing").hidden=false;
  $("workspace").classList.add("replay");
  $("replayPairs").textContent=[...new Set(current.map(r=>r.source+"/"+r.bank))].length;
  $("replayLabel").textContent=$("replayPairs").textContent==="1"?"document pair":"document pairs";
  window.scrollTo(0,0);
  $("skip").focus({preventScroll:true});
  const duration=3000;
  const stages=["Reading saved excerpts","Comparing policy clauses","Preparing the review queue"];
  const start=performance.now();
  $("playbar").max=stages.length;
  for(const [i,msg] of stages.entries()){
    if(!playing || id!==replayId) return;
    $("stage").textContent=msg;
    $("playbar").value=i+1;
    const deadline=start+duration*(i+1)/stages.length;
    await new Promise(resolve=>setTimeout(resolve,Math.max(0,deadline-performance.now())));
  }
  if(id===replayId) finish();
}
$("new").onclick=()=>{
  const back=()=>{
    $("modal").close();nav.hidden=layout.hidden=true;
    $("workspace").hidden=$("setup").hidden=$("canvas").inert=false;
    $("playing").hidden=true;
    $("workspace").classList.remove("replay");
    build();window.scrollTo(0,0);
  };
  if(!decisions.size) return back();
  modal("Start another analysis?",'<p>A new run clears this review log.</p><button id="again" class="primary">Continue</button>');
  $("again").onclick=()=>{decisions.clear();back()};
};
$("simulate").onchange=build;
$("run").onclick=run;
$("skip").onclick=finish;
document.addEventListener("keydown",e=>{
  if(e.key==="Enter"&&!e.repeat&&!$("modal").open&&!e.target.closest("button,input,textarea,select,a")) {e.preventDefault();run()}
});
new ResizeObserver(draw).observe($("canvas"));
async function loadArchive(){
  const response=await fetch("./analysis.json");
  if(!response.ok) throw Error("Archive unavailable");
  const data=await response.json();
  if(data.version!==1) throw Error("Unsupported format");
  documents=data.documents;
  for(const [id,d] of Object.entries(documents)){
    if(!/^[a-z0-9-]+$/.test(id)||new URL(d.url).protocol!=="https:") throw Error("Invalid document");
    d.title=safe(d.title);d.description=safe(d.description);d.url=safe(d.url);
  }
  records=data.findings.map(r=>{
    if(!types[r.status]||!documents[r.source]||!documents[r.bank]||!r.pages.every(n=>n===null||Number.isInteger(n))||
      (r.values&&!r.values.every(Number.isFinite))||!/^[a-z-]+\.jsonl$/.test(r.run)) throw Error("Invalid record");
    for(const key of ["title","summary","action","rule","policy","unit"]) r[key]=safe(r[key]);
    return r;
  });
  build();
}
loadArchive().catch(()=>{$("coverage").textContent="Saved results unavailable. Reload the hosted demo to try again."});
