"use strict";
const $ = id => document.getElementById(id);
let token, role, current;
function node(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}
async function api(path, body) {
  const headers = {Authorization: "Bearer " + token};
  if (body && !(body instanceof File)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(path, {headers, method: body ? "POST" : "GET", body});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Request rejected");
  return result;
}
function action(fn) {
  return async event => {
    event.preventDefault();
    $("message").textContent = "Working locally…";
    $("work").inert = true;
    try {
      await fn(event);
      $("message").textContent = role ? "Signed in as " + role : "";
    } catch (e) {
      $("message").textContent = e.message;
    } finally {
      $("work").inert = false;
    }
  };
}
function source(label) {
  const panel = $("source").content.firstElementChild.cloneNode(true);
  $("sources").append(panel);
  panel.querySelector("h2").textContent = label;
  const [upload, page] = panel.querySelectorAll("input");
  const list = panel.querySelector("select"), area = panel.querySelector("textarea");
  let doc;
  function render() {
    $("hits").replaceChildren();
    area.value = doc?.pages[Number(page.value)-1]?.text || "";
    panel.querySelector("span").textContent = doc ? " / " + doc.pages.length : "";
  }
  async function load() {
    doc = null;
    render();
    if (list.value) doc = await api("/documents/" + list.value);
    page.value = 1;
    page.max = doc?.pages.length || 1;
    render();
  }
  list.onchange = action(load);
  page.oninput = render;
  upload.onchange = action(async () => {
    const file = upload.files[0];
    if (!file) return;
    const result = await api("/documents?name=" + encodeURIComponent(file.name), file);
    await refresh();
    list.value = result.id;
    await load();
  });
  return {
    populate(items) {
      const old = list.value;
      list.replaceChildren(new Option("Select a document", ""), ...items.map(x => new Option(x.name, x.id)));
      list.value = old;
    },
    id: () => doc?.id,
    select(c) {
      if (c.document !== doc?.id) throw new Error("Policy changed");
      page.value = c.page;
      render();
      const raw = doc.pages[c.page - 1].text;
      const start = Array.from(raw).slice(0, c.start).join("").replace(/\r\n?/g,"\n").length;
      area.focus();
      area.setSelectionRange(start, start + c.text.replace(/\r\n?/g,"\n").length);
    },
    citation() {
      const text = area.value.slice(area.selectionStart, area.selectionEnd);
      if (!doc || !text.trim() || Array.from(text).length > 1400)
        throw new Error("Select 1–1,400 characters in " + label);
      const raw = doc.pages[Number(page.value)-1].text;
      const offsets = [0];
      for (let i = 0; i < raw.length;) {
        i += raw.startsWith("\r\n", i) ? 2 : 1;
        offsets.push(i);
      }
      const pos = offsets[area.selectionStart];
      return {document: doc.id, digest: doc.digest, page: Number(page.value),
        start: Array.from(raw.slice(0,pos)).length, text: raw.slice(pos, offsets[area.selectionEnd])};
    }
  };
}
const rule = source("Regulatory rule"), policy = source("Bank policy");
async function refresh() {
  const data = await api("/session");
  role = data.role;
  [rule,policy].forEach(s => s.populate(data.documents));
  $("history").replaceChildren(...data.runs.map(k => new Option(k, k)));
}
$("connect").onsubmit = action(async () => {
  token = $("key").value;
  $("key").value = "";
  await refresh();
  $("key").hidden = $("connect").querySelector("button").hidden = true;
  $("leave").hidden = $("work").hidden = false;
  $("analyst").hidden = role !== "analyst";
});
$("leave").onclick = () => location.reload();
$("find").onclick = action(async () => {
  if (!policy.id()) throw new Error("Select a policy");
  const hits = await api("/search", {rule: rule.citation(), policy: policy.id()});
  $("hits").replaceChildren(...hits.map(hit => {
    const b = node("button", "Page " + hit.page + " · " + hit.text.slice(0,120) + "…");
    b.onclick = action(() => policy.select(hit));
    return b;
  }));
});
async function show(run) {
  if (!run) throw new Error("Select a review");
  const [r, decision] = await api("/reviews/" + run);
  current = r.run;
  const report = $("report");
  report.replaceChildren(node("h2",r.finding.status.replaceAll("_"," ")), node("p",r.finding.reasons.join(" ")));
  for (const [name, c] of [["Rule",r.rule],["Policy",r.policy]]) {
    const d = await api("/documents/" + c.document);
    report.append(node("strong",name + " · " + d.name + " · p. " + c.page), node("blockquote",c.text));
  }
  report.append(node("p", r.model + " · " + r.opinion.relation + " · " + r.opinion.reason));
  report.append(node("small", r.time + " · " + r.actor));
  if (decision) report.append(node("p",decision.status + " · " + decision.comment + " · " + decision.time));
  $("decision").hidden = !!decision || role !== "checker";
  $("decision").querySelector("button").disabled = r.finding.status === "insufficient";
}
$("load").onclick = action(() => show($("history").value));
$("compare").onclick = action(async () => {
  const r = await api("/reviews",{rule: rule.citation(), policy: policy.citation()});
  await refresh();
  await show(r.run);
});
$("decision").onsubmit = action(async e => {
  await api("/reviews/" + current, {decision:e.submitter.value,comment:$("comment").value});
  $("comment").value = "";
  await show(current);
});
