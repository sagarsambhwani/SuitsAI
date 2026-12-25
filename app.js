"use strict";
const $ = id => document.getElementById(id);
const paths = {
  info:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6M12 7v.2",
  reset:"M3 11a9 9 0 1 1 2 7M3 4v7h7",close:"M6 6l12 12M6 18 18 6",
  prev:"M15 5l-7 7 7 7",next:"M9 5l7 7-7 7",go:"M5 19 19 5M7 5h12v12",
  atm:"M3 4h18v6H3zM6 8v12h12V8M10 14a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  clock:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
  card:"M2 5h20v14H2zM2 9h20M6 15h4",
  file:"M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h6",
  shield:"M12 2 3 6v6q0 6 9 10 9-4 9-10V6zM8 12l3 3 5-6",
  book:"M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4q-6-1-10 2v15",
  edit:"M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4",check:"M4 12l5 5L20 6"
};
function icon(key,size=17){
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
}
document.querySelectorAll("[data-icon]").forEach(el=>el.innerHTML=icon(el.dataset.icon));
const findings = [
  {
    name:"ATM reversal deadline", title:"Delayed ATM reversals", icon:"atm", type:"gap",
    area:"Payments", metric:"Reversal deadline", delta:"2 days longer", values:[5,7], unit:"days",
    summary:"The policy allows seven days to reverse a failed withdrawal. The rule allows five.",
    rule:"When an account is debited but no cash is dispensed, the bank must reverse the debit *within 5 calendar days* of the transaction.",
    policy:"For an ATM withdrawal where the account is debited but no cash is dispensed, we reverse the debit *within 7 calendar days* of the transaction.",
    refs:["Payment rules · § 4.2","ATM policy · § 3.1"], scope:"Domestic withdrawals at bank-operated ATMs. Day zero is the transaction date.",
    action:"Shorten the reversal window to five calendar days. Ask Payment Operations for settlement records to verify actual turnaround."
  },
  {
    name:"Dispute acknowledgment", title:"Missing acknowledgment terms", icon:"clock", type:"missing",
    area:"Customer care", metric:"Acknowledgment deadline", delta:"Timing unclear", values:[3,null], unit:"days",
    summary:"The policy promises a prompt reply without specifying a deadline.",
    rule:"The bank must acknowledge receipt of a written dispute *within 3 business days*.",
    policy:"Our service team will acknowledge written disputes *promptly* after receipt.",
    refs:["Dispute rules · § 2.4","Service handbook · § 6.2"], scope:"Written disputes received through the customer portal. Resolution deadlines are outside this review.",
    action:"Request the service standard that defines “promptly” and a sample of timestamped acknowledgments."
  },
  {
    name:"Card fee disclosure", title:"Advance notice of card fees", icon:"card", type:"match",
    area:"Cards", metric:"Minimum notice", delta:"Same notice period", values:[30,30], unit:"days",
    summary:"Both passages require 30 days of advance notice before a card fee increases.",
    rule:"Give cardholders written notice *at least 30 days* before an annual fee increase takes effect.",
    policy:"We send cardholders written notice *at least 30 days* before increasing their annual fee.",
    refs:["Card rules · § 7.1","Pricing policy · § 2.5"], scope:"Annual fee increases on existing personal cards. Both documents use calendar days.",
    action:"Keep the wording. Check a sample of notices against fee changes to confirm delivery dates."
  },
  {
    name:"Record retention", title:"Short retention period", icon:"file", type:"gap",
    area:"Records", metric:"Minimum retention", delta:"2 years short", values:[6,4], unit:"years",
    summary:"The policy permits disposal two years before the required retention period ends.",
    rule:"Keep account closure records for *at least 6 years* after closure.",
    policy:"Account closure records are *deleted after 4 years* from the date an account is closed.",
    refs:["Records standard · § 5.3","Archive policy · § 8.1"], scope:"Closed deposit accounts without a legal hold.",
    action:"Extend retention to at least six years and verify the archive deletion schedule with Records Management."
  },
  {
    name:"Identity checks", title:"Unresolved identity exception", icon:"shield", type:"missing",
    area:"Onboarding", metric:"Scope of verification", delta:"Appendix needed",
    summary:"The policy relies on an exception whose eligibility criteria are missing.",
    rule:"Verify each applicant before opening an account *unless an exemption in Appendix A applies*.",
    policy:"Applicants referred by a partner *may skip verification* when opening an account.",
    refs:["Identity standard · § 1.2","Onboarding guide · § 4.3"], scope:"New personal accounts. Appendix A is absent from the sample document set.",
    action:"Obtain Appendix A and check whether partner referrals qualify before accepting the exception."
  }
];
const labels={gap:"Possible gap",missing:"Needs evidence",match:"Terms aligned",done:"Reviewed"};
const decisions = new Map();
let selected=0, filter="All", log=false;
const status=(type,badge=false)=>`<span class="status ${type} ${badge?"badge":""}">${labels[type]}</span>`;
const quote=text=>text.replace(/\*([^*]+)\*/g,"<mark>$1</mark>");
function visible(){
  return findings.map((_,i)=>i).filter(i=>filter==="All" || decisions.has(i)===(filter==="Reviewed"));
}
function drawer(open){
  $("drawer").classList.toggle("open",open);
  $("collapse").setAttribute("aria-expanded",String(open));
  $("collapse").textContent=open?"Hide list":"Show list";
}
function show(i){
  selected=i;
  log=false;
  drawer(false);
  render();
  $("detail").focus({preventScroll:true});
  window.scrollTo(0,0);
}
function sidebar(){
  $("count").textContent=findings.length;
  $("filters").innerHTML=["All","Open","Reviewed"].map(f=>`<button aria-pressed="${f===filter}">${f}</button>`).join("");
  $("filters").querySelectorAll("button").forEach(b=>b.onclick=()=>{
    filter=b.textContent; selected=visible()[0]; log=false;render();
  });
  $("list").innerHTML=visible().map(i=>{
    const f=findings[i];
    return `<button class="item" data-index="${i}" aria-current="${!log && selected===i}">
      <span class="tile">${icon(f.icon,20)}</span><span><b>${f.name}</b>${status(decisions.has(i)?"done":f.type)}</span></button>`;
  }).join("") || '<p class="empty">No findings in this view.</p>';
  $("progress").textContent=`${decisions.size} of ${findings.length}`;
  document.querySelector("progress").value=decisions.size;
}
function chart(f){
  if(!f.values) return `<section class="panel chart"><div class="row"><h3>${f.metric}</h3><span class="delta">${f.delta}</span></div><p>${f.scope}</p></section>`;
  const max=Math.max(...f.values);
  return `<section class="panel chart"><div class="row"><h3>${f.metric}</h3><span class="delta">${f.delta}</span></div>
    ${f.values.map((v,i)=>`<div class="measure ${i?"policy":""}"><span>${i?"Bank policy":"Rule"}</span>
    <div class="track" aria-hidden="true"><i style="width:${100*v/max}%"></i>${i && v>f.values[0]?`<em style="left:${100*f.values[0]/max}%"></em>`:""}</div>
    <b>${v?v+" "+f.unit:"Unstated"}</b></div>`).join("")}</section>`;
}
function render(){
  sidebar();
  $("queue").setAttribute("aria-pressed",String(!log));
  $("log").setAttribute("aria-pressed",String(log));
  const main=$("detail"), f=findings[selected], ids=visible(), n=ids.indexOf(selected);
  if(log){
    main.innerHTML='<h1>Review log</h1><p class="summary">Sample decisions stay in this tab until you reset or reload.</p>';
    if(!decisions.size) main.innerHTML+='<div class="panel empty">No decisions yet. <button class="link" id="start">Open the first finding</button></div>';
    if($("start")) $("start").onclick=()=>{filter="All";show(0)};
    for(const [i,d] of decisions){
      const entry=document.createElement("article");
      entry.className="panel record";
      entry.innerHTML=`<div class="row"><h3>${findings[i].name}</h3><b>${d.choice}</b></div><p></p><button class="link" data-index="${i}">Open finding ${icon("go")}</button>`;
      entry.querySelector("p").textContent=d.note;
      main.append(entry);
    }
  }else if(!f){
    main.innerHTML='<div class="panel empty">No findings in this view. <button class="link" id="all">View all findings</button></div>';
    $("all").onclick=()=>{filter="All";show(0)};
  }else{
    main.className=f.type;
    main.innerHTML=`<div class="row meta"><span>${f.area} &nbsp; / &nbsp; Finding ${String(selected+1).padStart(2,"0")}</span>
      <div class="step"><button id="prev" aria-label="Previous finding" ${n<=0?"disabled":""}>${icon("prev")}</button>
      <button id="next" aria-label="Next finding" ${n>=ids.length-1?"disabled":""}>${icon("next")}</button></div></div>
      <div class="row title"><h1>${f.title}</h1>${status(f.type,true)}</div><p class="summary">${f.summary}</p>
      ${chart(f)}
      <div class="row"><h2>Source evidence</h2><small>Fictional examples</small></div>
      <div class="evidence">${["rule","policy"].map((k,i)=>`<article class="panel quote">
      <div class="inline">${icon(i?"file":"book",18)}${i?"Bank policy":"Regulatory rule"}</div><p>${quote(f[k])}</p>
      <button class="link" data-source="${i}">${f.refs[i]} ${icon("go",14)}</button></article>`).join("")}</div>
      <section class="panel next"><span class="tile">${icon("edit",19)}</span><div><h3>Recommended action</h3><p>${f.action}</p></div></section>
      <div class="actions"><small>${decisions.has(selected)?"Reviewed · "+decisions.get(selected).choice:"Written policy only · Execution unverified"}</small>
      <button class="outline" id="scope">View scope</button>
      <button class="primary" id="review">${icon("check")}${decisions.has(selected)?"Edit decision":"Review finding"}</button></div>`;
    $("prev").onclick=()=>show(ids[n-1]);
    $("next").onclick=()=>show(ids[n+1]);
    $("scope").onclick=()=>modal("Review scope",`<p>${f.scope}</p><p class="muted">These sample documents describe written commitments. No operational records have been assessed.</p>`);
    main.querySelectorAll("[data-source]").forEach(b=>b.onclick=()=>{
      const i=Number(b.dataset.source);
      modal(f.refs[i],`<p class="muted">Fictional ${i?"bank policy":"rule"} · Selected passage</p><p>${quote(i?f.policy:f.rule)}</p><p><b>Scope</b></p><p>${f.scope}</p>`);
    });
    $("review").onclick=review;
  }
  document.querySelectorAll("[data-index]").forEach(b=>b.onclick=()=>{
    const i=Number(b.dataset.index);if(!visible().includes(i)) filter="All";show(i);
  });
}
function modal(title,body){
  $("modalTitle").textContent=title;$("body").innerHTML=body;$("modal").showModal();
}
function review(){
  const old=decisions.get(selected), f=findings[selected];
  modal("Review finding",`<p>${f.title}</p><form id="form"><label>Decision<select id="choice">
    <option value="">Select a decision</option>${f.type==="missing"?"":"<option>Accept finding</option>"}<option>Request evidence</option><option>Reject finding</option></select></label>
    <label>Reason<textarea id="note" required maxlength="600" placeholder="Explain your decision"></textarea></label>
    <small>Use sample text only. Nothing is sent or published.</small>
    <div class="actions"><button class="primary" type="submit">Save decision</button></div></form>`);
  $("choice").required=true;
  if(old){$("choice").value=old.choice;$("note").value=old.note}
  $("note").oninput=()=> $("note").setCustomValidity("");
  $("form").onsubmit=e=>{
    e.preventDefault();
    const note=$("note").value.trim();
    if(!note){$("note").setCustomValidity("Enter a reason.");$("note").reportValidity();return}
    decisions.set(selected,{choice:$("choice").value,note});
    $("modal").close();
    if(filter==="Open") selected=visible()[0];
    render();
    $("detail").focus();
  };
}
$("about").onclick=()=>modal("About this demo","<p>Explore five fictional reviews. Open a source, compare the wording, then record a sample decision in the review log.</p><p>All findings are prewritten. The demo runs entirely in your browser without uploads, model calls or publishing. Reloading clears your session.</p>");
$("reset").onclick=()=>{
  modal("Reset demo?","<p>This clears all sample decisions in this tab.</p><div class='actions'><button class='primary' id='confirm'>Reset demo</button></div>");
  $("confirm").onclick=()=>{decisions.clear();filter="All";$("modal").close();show(0)};
};
$("close").onclick=()=>$("modal").close();
$("collapse").onclick=()=>drawer(!$("drawer").classList.contains("open"));
$("log").onclick=()=>{drawer(false);log=true;render()};
$("queue").onclick=()=>{filter="All";show(selected??0)};
render();
