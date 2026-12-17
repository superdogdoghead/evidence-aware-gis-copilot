"use strict";
const $ = id => document.getElementById(id);
const roles = ["primary","comparison"], slots = ["alkis","osm"];
const defaults = {min_area_m2:4, iou:0.5, larger_fraction:0.65, smaller_fraction:0.1};
const terms = ["definition","statistical_object","aggregation","temporal_basis","conditions","uncertainty"];
let prior;
let owner, view, map, selected, savedText, stale = "", screen, serial = 0;
const loaded = new Set(), rows = [], scopes = {};
function node(parent, tag, text) {
  const x = document.createElement(tag);
  if (text !== undefined) x.textContent = text;
  parent.append(x);
  return x;
}
function details(parent, text) {
  const x = node(parent,"details");
  node(x,"summary",text);
  return x;
}
function dump(parent, title, data) {
  node(details(parent,title),"pre",JSON.stringify(data,null,2));
}
function input(parent, title, value="", type="text") {
  const label = node(parent,"label",title+" ");
  const x = node(label,type==="textarea" ? type : Array.isArray(type) ? "select" : "input");
  if (Array.isArray(type)) for (const v of type) x.add(new Option(v,v));
  else if (type !== "textarea") x.type = type;
  if (type==="checkbox") x.checked = value;
  else x.value = value ?? "";
  if (type==="number") x.step = "any";
  return x;
}
function message(text,warning=false) {
  $("message").textContent = text;
  $("message").className = warning ? "warn" : "";
}
async function api(action, data={}) {
  const file = data instanceof File;
  const response = await fetch("/api/generic/"+action,{method:"POST",
    headers:{"X-Workspace":owner||"", "Content-Type":file?"application/octet-stream":"application/json"},
    body:file ? data : JSON.stringify(data)});
  const result = await response.json();
  if (!response.ok) throw Error(result.error);
  return result;
}
async function run(fn) {
  document.body.inert = true;
  message("Processing locally…");
  try { await fn(); }
  catch(e) { message(e.message,true); }
  finally { document.body.inert = false; }
}
function page(name) {
  screen = name;
  for (const key of ["import","explore","compare","deliver"]) $(key).setAttribute("aria-current",key===name);
  $("sources").hidden = name!=="import";
  $("settings").hidden = !["explore","compare"].includes(name) || !view?.explore;
  $("delivery").hidden = name!=="deliver";
  $("candidates").hidden = !view?.project || name==="explore";
  $("locate").hidden = !selected || name==="explore";
  $("rebind").hidden = !savedText;
  if (name==="import" && !view?.project) {
    $("side").replaceChildren();
    node($("side"),"h2","Research evidence");
    node($("side"),"p","Select two layers, then explore their fields. No mapping is confirmed automatically.");
  }
  if (map) map.drawSoon();
}
function invalidate(reason) {
  if (reason==="Source changed" && view) {
    view.explore=null;
    view.map=null;
    draw();
  }
  if (!view?.project) {
    if (screen==="explore") message("Draft edited · refresh profiles to apply changes");
    return;
  }
  if (stale && reason!=="Source changed") return;
  stale = reason;
  if (reason!=="Source changed") api("dirty").catch(()=>{});
  message("Historical only · "+reason+" · recompute before review or export",true);
  if (screen!=="explore") evidence();
}
function importBox(slot,i) {
  const box = node($("uploads"),"div");
  box.className = "card";
  node(box,"h3",i?"Comparison":"Primary");
  const file = input(box,"Choose file","","file");
  file.accept = ".geojson,.json,.gpkg";
  const config = node(box,"div"), status = node(box,"p");
  file.onchange = () => run(async()=>{
    if (!file.files.length) return;
    invalidate("Source changed");
    loaded.delete(slot);
    config.replaceChildren();
    status.replaceChildren();
    $("demo")?.remove();
    const f = file.files[0];
    const staged = await api("stage?role="+slot+"&name="+encodeURIComponent(f.name),f);
    const layers = staged.layers.filter(l=>l.supported).map(l=>l.name);
    if (!layers.length) throw Error("No supported polygon layer");
    const layer = input(config,"Layer",layers[0],layers);
    const crs = input(config,"CRS override if required");
    crs.placeholder = "Use source CRS";
    node(config,"button","Open layer").onclick = () => run(async()=>{
      const result = await api("open",{role:slot,token:staged.token,layer:layer.value,crs:crs.value.trim()});
      loaded.add(slot);
      config.replaceChildren();
      status.textContent = [result.source.layer,result.source.source_crs,result.source.count+" imported",
        ...Object.entries(result.validity).map(([k,v])=>v+" "+k)].join(" · ");
      dump(status,"Source identity",result.source);
      message(loaded.size===2?"Ready to explore or rebind a project":"Open the second layer");
    });
    message("Check the layer and CRS, then open it");
  });
}
function names(role) { return view.explore.profiles[role].map(p=>p.identity.field); }
function settings(config) {
  rows.length=0;
  $("rows").replaceChildren();
  $("scope").replaceChildren();
  for (const role of roles) {
    const s = config?.scopes[role];
    scopes[role] = [input($("scope"),role+" filter · blank = all",s?.field||"",["",...names(role)]),
                    input($("scope"),"Equals",s?.value||"")];
  }
  $("rule").replaceChildren();
  for (const [k,v] of Object.entries(config?.rule||defaults))
    input($("rule"),k.replaceAll("_"," "),v,"number").id=k;
  config?.mapping.mappings.forEach(m=>pair(m));
}
function pair(m) {
  const box = details($("rows"),"Field pair");
  box.open = !m;
  const id = m?.id || "pair-"+(++serial);
  serial = Math.max(serial,Number(id.split("-")[1])||0);
  const a = input(box,"Primary field",m?.primary.field||"",["",...names("primary")]);
  const b = input(box,"Comparison field",m?.comparison.field||"",["",...names("comparison")]);
  const type = input(box,"Declared type",m?.declared_type||"continuous",["continuous","integer","categorical","text"]);
  const method = input(box,"Method",m?.method||"numeric",["numeric","exact","observe"]);
  const numeric = node(box,"div");
  const grid = node(numeric,"div"); grid.className="grid";
  const u = input(grid,"Primary unit",m?.units.primary);
  const v = input(grid,"Other unit",m?.units.comparison);
  const abs = input(grid,"± primary unit",m?.tolerance?.value,"number");
  const rel = input(grid,"± relative %",m?.relative_tolerance_percent,"number");
  const parser = input(numeric,"Parse numbers",m?.parsing||"native",["native","decimal_string"]);
  node(numeric,"small","m · cm · ft · m² · ha · kWh · MWh · count · 1");
  const policy = details(box,"Missing values & provenance");
  const sent = roles.map(r=>input(policy,r+" sentinels · JSON array",JSON.stringify(m?.missing[r]||[])));
  const provenance = input(policy,"Mapping source",m?.provenance.evidence[0]||"Manual field pairing");
  const confirm = input(box,"Mapping",m?.confirmation||"pending",["pending","confirmed","excluded"]);
  const science = details(box,"Conditional comparison");
  node(science,"p","Declare compatibility only with supporting knowledge. Unit conversion follows the local registry.");
  const fields = terms.map(k=>input(science,k.replaceAll("_"," "),m?.declaration?.[k]));
  const zero = input(science,"Meaningful zero",m?.declaration?.meaningful_zero,"checkbox");
  const declared = input(science,"I declare compatibility",!!m?.declaration,"checkbox");
  function sync() {
    numeric.hidden = method.value!=="numeric";
    box.firstChild.textContent = (a.value||"Primary")+" ↔ "+(b.value||"Comparison")+" · "+confirm.value;
  }
  box.addEventListener("input",e=>{
    if (e.target===type) method.value=["integer","continuous"].includes(type.value)?"numeric":"exact";
    if (!science.contains(e.target) && e.target!==confirm) confirm.value="pending";
    if (e.target!==declared) declared.checked=false;
    sync();
  });
  sync();
  const read = () => {
    const n = !numeric.hidden, units = n?[u.value.trim()||null,v.value.trim()||null]:[null,null];
    const status = !n?"not_applicable":!units.every(Boolean)?"unknown":units[0]===units[1]?"same":"conversion_proposed";
    if (!a.value || !b.value) throw Error("Choose both fields or remove the empty mapping");
    if (declared.checked && (confirm.value!=="confirmed" || fields.some(f=>!f.value.trim())))
      throw Error("Confirm the mapping and complete the compatibility terms");
    return {id,primary:a.value,comparison:b.value,declared_type:type.value,method:method.value,
      parsing:n?parser.value:"native", units:{status,primary:units[0],comparison:units[1]},
      tolerance:n&&abs.value!==""?{value:Number(abs.value),unit:units[0]}:null,
      relative_tolerance_percent:n&&rel.value!==""?Number(rel.value):null,
      missing:{policy:"propagate",primary:JSON.parse(sent[0].value),comparison:JSON.parse(sent[1].value)},
      provenance:{actor:"local researcher",evidence:[provenance.value]},confirmation:confirm.value,
      declaration:declared.checked?{...Object.fromEntries(terms.map((k,i)=>[k,fields[i].value])),
        compatible:true,meaningful_zero:zero.checked}:null};
  };
  rows.push(read);
  node(box,"button","Remove").onclick=()=>{rows.splice(rows.indexOf(read),1);box.remove();invalidate("Mapping removed");};
}
function request() {
  return {objective:$("objective").value,rows:rows.map(read=>read()),
    scopes:Object.fromEntries(roles.map(r=>{
      const [a,b]=scopes[r]||[];
      return [r,a?.value?{mode:"filter",field:a.value,value:b.value}:{mode:"all"}];
    })), rule:Object.fromEntries(Object.keys(defaults).map(k=>[k,$(k)?Number($(k).value):defaults[k]]))};
}
function profiles() {
  const panel=$("side");
  panel.replaceChildren();
  node(panel,"h2","Field inventory");
  const search=input(panel,"Search fields","","search");
  const list=node(panel,"div");
  function render() {
    list.replaceChildren();
    for (const role of roles) {
      node(list,"h3",role);
      for (const field of view.explore.profiles[role]) {
        const name=field.identity.field;
        if (!name.toLowerCase().includes(search.value.toLowerCase())) continue;
        const d=details(list,name+" · "+Object.keys(field.inferred.candidates).join(", "));
        const c=field.scoped.counts;
        node(d,"p",c.present+" present · "+(c.null+c.absent+c.blank)+" missing · "+(c.invalid+c.nonfinite)+" invalid");
        node(d,"p","Unit hints: "+(Object.keys(field.inferred.units).join(", ")||"none")+" · "+
          (field.inferred.ambiguity.join(", ")||"No ambiguity flagged"));
        dump(d,"Scope distribution",field.scoped);
        dump(d,"Imported & geometry eligible",field.observed);
        dump(d,"Declared parsing by mapping",field.declared_states);
        node(d,"button","Ignore in list").onclick=()=>d.remove();
      }
    }
    dump(list,"Suggestions · unconfirmed",view.explore.suggestions);
    node(list,"small","Only manually paired fields enter comparison.");
  }
  search.oninput=render; render();
}
function members() {
  if (!selected || !view?.map || screen==="explore") return [];
  const c=view.project.snapshot.result.cases.find(x=>x.id===selected);
  return slots.flatMap(source=>c.members[source].map(uid=>({source,uid,focused:true})));
}
function draw() {
  $("mapTitle").textContent=view.map?"Study area":"Rebind sources";
  $("canvas").hidden=$("tools").hidden=!view.map?.bounds;
  $("empty").hidden=!!view.map?.bounds;
  if (!view.map?.bounds) {
    $("empty").textContent=stale?"Historical evidence · rebind original files to restore map":"No eligible footprints";
    return;
  }
  if (map) map.setData(view.map);
  else map=new FootprintMap({data:view.map,stage:$("stage"),canvas:$("canvas"),
    renderScale:(m,pixels)=>{$("scale").textContent=m+" m";$("scale").style.width=Math.min(105,pixels)+"px";},
    enabled:s=>$(s).checked,active:()=>[],inspected:members,onMove:()=>{},
    onHits:hits=>{
      const ids=[...new Set(hits.map(h=>view.map.features[h.source][h.id].case))].filter(Boolean);
      if (ids.length) choose(ids[(ids.indexOf(selected)+1)%ids.length]);
    }});
  map.drawSoon();
}
function choose(id) {
  selected=id;
  view.project.selected=id;
  page("compare"); evidence();
  for (const b of $("list").children) b.setAttribute("aria-current",b.dataset.id===id);
}
function cases() {
  const all=view.project.snapshot.result.cases;
  $("count").textContent=all.length+" candidates";
  $("list").replaceChildren();
  for (const c of all) {
    if (!(c.id+" "+c.relation).toLowerCase().includes($("find").value.toLowerCase())) continue;
    const b=node($("list"),"button",c.id+" · "+c.relation.replaceAll("_"," "));
    b.dataset.id=c.id;
    b.setAttribute("aria-current",selected===c.id);
    b.onclick=()=>choose(c.id);
  }
}
function evidence() {
  const panel=$("side"), p=view.project, s=p.snapshot, r=s.result;
  panel.replaceChildren();
  panel.scrollTop=0;
  if (stale) node(panel,"h3","Historical · "+stale);
  dump(panel,"Snapshot · "+s.sha256.slice(0,12),{objective:s.objective,sha256:s.sha256,sources:r.metadata.sources,
    configuration:r.metadata.configuration});
  if (!selected) return node(panel,"p","No candidates");
  const c=r.cases.find(x=>x.id===selected);
  node(panel,"h2",selected+" · "+c.relation.replaceAll("_"," "));
  node(panel,"p","Spatial candidate · identity unverified");
  if (c.warnings.length) node(panel,"strong",c.warnings.join(" · "));
  dump(panel,"Overlap & members",{members:c.members,intersections:r.intersections.filter(edge=>
    slots.some(slot=>c.members[slot].includes(edge[slot])))});
  for (const f of r.facts.filter(x=>x.case_id===selected)) {
    const row=r.metadata.configuration.mapping.mappings.find(x=>x.id===f.mapping_id);
    const card=node(panel,"div"); card.className="fact";
    node(card,"strong",row.primary.field+" → "+row.comparison.field);
    const m=f.metrics, d=view.display[f.evidence_id];
    if (m) {
      const pair=node(card,"div");
      pair.className="readings";
      for (const role of roles) {
        const col=node(pair,"div");
        node(col,"small",role==="primary"?"Primary":"Comparison");
        node(col,"b",String(f.observations[role].raw)+" "+row.units[role]);
      }
      node(card,"output",d.signed+" "+m.unit+" · "+m.direction);
      node(card,"p",d.primary+" → "+d.comparison+" "+m.unit+" · absolute "+d.absolute+" "+m.unit);
      node(card,"p","Relative "+(m.relative_reason?"undefined · "+m.relative_reason:d.relative_percent+"%"));
      if ("within_absolute" in m) node(card,"b",(m.within_absolute?"Within":"Outside")+" ±"+d.absolute_limit+" "+m.unit);
      if ("within_relative" in m) node(card,"p",m.within_relative?"Within relative tolerance":"Outside relative tolerance");
      node(card,"small","Rounded · conditional on declared compatibility");
    }
    if ("literal_equal" in f) node(card,"h3",f.literal_equal?"Literal match":"Literal disagreement");
    if (f.reasons.length) node(card,"p",f.reasons.join(" · ").replaceAll("_"," "));
    if (f.observations) node(details(card,"Raw observations"),"pre",view.raw[f.evidence_id]);
    dump(card,"Exact facts & citation",f);
  }
  node(panel,"h3",stale?"Historical review":"Review · save under Deliver");
  const previous=p.reviews[selected];
  if (stale) {
    node(panel,"p",previous?.state||"Not reviewed");
    node(panel,"pre",previous?.note||""); return;
  }
  const state=input(panel,"Workflow status",previous?.state||"Not reviewed",["Not reviewed",...view.states]);
  const note=input(panel,"Research notes",previous?.note||"","textarea");
  note.rows=3;
  function record() {
    if (state.value==="Not reviewed") delete p.reviews[selected];
    else p.reviews[selected]={snapshot:s.sha256,case:selected,state:state.value,note:note.value};
  }
  state.onchange=record;
  note.oninput=()=>{if(state.value==="Not reviewed") state.value="Needs investigation";record();};
  node(panel,"small","Review does not establish scientific correctness.");
}
function accept(data,restore=false) {
  if (!restore && data.project.snapshot.sha256===prior?.snapshot.sha256) {
    data.project.reviews=prior.reviews;
    data.project.selected=prior.selected;
  }
  prior=data.project;
  view=data;
  stale=data.status==="current"?"":data.status;
  const p=data.project;
  selected=p?.selected;
  if (restore) {
    $("objective").value=p.snapshot.objective;
    if (!stale) settings(p.snapshot.result.metadata.configuration);
  }
  page("compare");
  document.querySelectorAll("#rows > details").forEach((d,i)=>d.open=p.snapshot.result.metadata.configuration.mapping.mappings[i]?.confirmation==="pending");
  $("settings").parentElement.scrollTop=0;
  $("find").value="";
  cases(); evidence(); draw();
  const sum=p.snapshot.result.summary;
  message(stale?"Historical only · "+stale+" · Import both original layers and rebind":
    sum.case_count+" candidates · "+sum.overall.comparable+" comparable / "+sum.overall.evaluations+
    " evaluations · save project under Deliver",!!stale);
}
async function explore(reset) {
  if (loaded.size!==2) throw Error("Open both layers first");
  if (!reset && view?.project && !stale) {
    page("explore"); profiles(); message("Profiles current · return to Compare for reviews"); return;
  }
  const data=await api("explore",reset?{rows:[],rule:defaults,
    scopes:{primary:{mode:"all"},comparison:{mode:"all"}}}:request());
  view=data; stale=""; selected=null;
  if (reset) settings();
  page("explore"); profiles(); draw();
  message(roles.map((r,i)=>{
    const sample=view.explore.profiles[r][0];
    const total=d=>Object.values(d.counts).reduce((a,b)=>a+b,0);
    return sample?r+" · "+[sample.observed.imported,sample.observed.eligible,sample.scoped].map(total).join(" / "):r+" · no fields";
  }).join("     |     ")+"    · imported / eligible / in scope");
}
async function download(kind) {
  if (stale) throw Error("Recompute before export");
  const p=view.project, result=await api("deliver",{kind,snapshot:p.snapshot.sha256,reviews:p.reviews,selected});
  const link=document.createElement("a");
  link.download="generic-"+kind+(kind==="markdown"?".md":".json");
  link.href=URL.createObjectURL(new Blob([result.text],{type:result.mime+";charset=utf-8"}));
  link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  message("Local "+kind+" downloaded · full evidence");
}
$("import").onclick=()=>page("import");
$("inspect").onclick=()=>run(()=>explore(true));
$("refresh").onclick=()=>run(()=>explore(false));
$("explore").onclick=()=>{
  if (!view?.explore || stale==="Source changed") return $("inspect").click();
  page("explore"); profiles();
  message("Profiles reflect the last computation. Refresh after changing scope or parsing.");
};
$("settings").oninput=()=>invalidate("Configuration changed");
$("add").onclick=()=>{pair();invalidate("New mapping");};
$("run").onclick=()=>run(async()=>accept(await api("compare",request())));
$("compare").onclick=()=>{
  if (!view?.project) return message("Explore fields, pair them and select Compare candidates",true);
  page("compare");evidence();
};
$("deliver").onclick=()=>{
  if (!view?.project || stale) return message("Current comparison required · rebind or recompute",true);
  page("deliver"); evidence();
  const s=view.project.snapshot.result.summary;
  $("totals").replaceChildren();
  node($("totals"),"h3",s.overall.comparable+" comparable of "+s.overall.evaluations);
  dump($("totals"),"Population & exclusions",s);
};
for (const kind of ["project","markdown","evidence"])
  $(kind==="project"?"save":kind).onclick=()=>run(()=>download(kind));
$("project").onchange=()=>run(async()=>{
  const text=await $("project").files[0].text();
  $("project").value="";
  const result=await api("reopen",{text});
  savedText=text;accept(result,true);
});
$("rebind").onclick=()=>run(async()=>accept(await api("reopen",{text:savedText}),true));
$("find").oninput=cases;
for (const s of slots) $(s).onchange=()=>map?.drawSoon();
$("fit").onclick=()=>map.fit(view.map.bounds,40);
$("plus").onclick=()=>map.zoom(1.5);
$("minus").onclick=()=>map.zoom(1/1.5);
$("locate").onclick=()=>{
  const boxes=members().map(m=>map.shapes[m.source].get(m.uid).bounds);
  if (boxes.length) map.fit([0,1,2,3].map(i=>boxes.reduce((v,b)=>(i<2?Math.min:Math.max)(v,b[i]),boxes[0][i])));
};
// Preserve the full extent when moving between desktop and stacked layouts.
window.addEventListener("resize",()=>{
  if (view?.map?.bounds && map) map.fit(view.map.bounds,40);
});
$("demo").onclick=()=>run(async()=>{
  const data=await api("demo");
  slots.forEach((s,i)=>{
    loaded.add(s);
    $("uploads").children[i].querySelector("p").textContent="Synthetic · canopy"+i+".geojson";
  });
  accept(data,true);
  message("Forest example · synthetic data · select a plot to inspect its evidence");
});
slots.forEach(importBox);
page("import");
run(async()=>{owner=(await api("start")).owner;message("Choose two local polygon sources or open a saved project");});
