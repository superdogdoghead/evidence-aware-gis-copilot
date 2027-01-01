"use strict";
const $ = id => document.getElementById(id);
const roles = ["primary","comparison"], slots = ["alkis","osm"];
const defaults = {min_area_m2:4, iou:0.5, larger_fraction:0.65, smaller_fraction:0.1};
const terms = ["definition","statistical_object","aggregation","temporal_basis","conditions","uncertainty"];
let prior;
let versionReport=null, versionIndex=new Map();
let owner, view, map, selected, savedText, stale = "", screen, serial = 0, listOffset = 0;
let savedReviewsDigest = "[]", savedHistoryDigest = "[]", historicalReviews = [], activeAoi = null;
const PAGE_SIZE = 200;
const loaded = new Set(), rows = [], scopes = {};
const DEFAULT_GEOM_OBJECTIVE = "Geometry-first spatial correspondence check";
const DEMO_OBJECTIVE = "Synthetic forest canopy height";
const demoSlots = new Set();
let autoDemoObjective = false;
function checkSourcePair() {
  if (loaded.size!==2) throw Error("Open both layers first");
  if (demoSlots.size===1) throw Error("Replace the remaining synthetic layer before comparing your own data");
}
function compactKey(value) {
  const x=String(value);
  return x.length<=17?x:x.slice(0,7)+"…"+x.slice(-7);
}
function pct(value) {
  return value === null || value === undefined ? "N/A" : (value * 100).toFixed(1) + "%";
}
function canonicalReviews(reviews) {
  const entries = Object.entries(reviews || {}).sort(([a], [b]) => a.localeCompare(b));
  return JSON.stringify(entries);
}
function hasUnsavedReviews() {
  const rev = view?.project?.reviews;
  return Boolean(rev && (canonicalReviews(rev) !== savedReviewsDigest || JSON.stringify(historicalReviews) !== savedHistoryDigest));
}
// Browser recovery stores only notes/history + matching snapshot hash, never source
// bytes or geometries. A duplicated tab gets a new server workspace; copied
// session storage cannot bind anything until the same snapshot is recomputed.
const DRAFT_KEY="gis-polygon-review-drafts-v1", DRAFT_LIMIT=1024*1024;
let draftProblem=false, restoringDraft=false;
const ownedDrafts=new Set();
function readDrafts(){
  try {const raw=sessionStorage.getItem(DRAFT_KEY);if(!raw)return {};
    const d=JSON.parse(raw);return d&&typeof d==="object"&&!Array.isArray(d)?d:{};
  }catch(_){draftProblem=true;return {};}
}
function updateDraftBanner(){
  const entries=readDrafts(), sha=view?.project?.snapshot?.sha256, match=sha&&entries[sha]&&!stale;
  const count=Object.keys(entries).length;
  $("draftRecovery").hidden=!count&&!draftProblem;
  $("draftRestore").hidden=!match||ownedDrafts.has(sha);
  const info=draftProblem?I18N.pair("Draft storage unavailable, full, or an earlier draft needs recovery. Save your current project before leaving.","草稿存储不可用、已满或有待恢复的旧草稿。离开前请保存当前项目。"):match&&ownedDrafts.has(sha)?I18N.pair("Draft retained in this tab. Save the project to keep it.","草稿保留于本标签页，请保存项目以长期保留。") :match
    ?I18N.pair("A tab draft matches this snapshot. Restore replaces its recorded notes; inspect before saving.","本标签页草稿匹配此快照。恢复将替换该快照的备注，请复核后保存。")
    :I18N.pair("Tab draft retained. Reopen or recompute the exact original snapshot to restore notes.","本标签页保留草稿，请重开或重算完全一致的原始快照后恢复备注。");
  I18N.set($("draftInfo"),info);
}
function persistDraft(){
  if(restoringDraft||!view?.project||!hasUnsavedReviews())return;
  try{
    const p=view.project, entries=readDrafts(), sha=p.snapshot.sha256;
    if(entries[sha]&&!ownedDrafts.has(sha))throw Error("Restore existing draft before replacing it");
    entries[sha]={reviews:p.reviews,selected:selected??null,history:historicalReviews};
    const raw=JSON.stringify(entries);
    if(raw.length>DRAFT_LIMIT)throw Error("Draft capacity");
    sessionStorage.setItem(DRAFT_KEY,raw);ownedDrafts.add(sha);draftProblem=false;
  }catch(_){draftProblem=true;}
  updateDraftBanner();
}
function clearSavedDraft(){
  try{
    const entries=readDrafts(),p=view.project,d=entries[p.snapshot.sha256];
    if(d&&canonicalReviews(d.reviews)===canonicalReviews(p.reviews)&&JSON.stringify(d.history||[])===JSON.stringify(historicalReviews)){delete entries[p.snapshot.sha256];ownedDrafts.delete(p.snapshot.sha256);}
    for(const entry of historicalReviews){const d=entries[entry.snapshot];
      if(d&&canonicalReviews(d.reviews)===canonicalReviews(entry.reviews))delete entries[entry.snapshot];
    }
    sessionStorage.setItem(DRAFT_KEY,JSON.stringify(entries));draftProblem=false;
  }catch(_){draftProblem=true;}
  updateDraftBanner();
}
window.addEventListener("beforeunload",e=>{
  if(hasUnsavedReviews()){persistDraft();e.preventDefault();e.returnValue="";}
});
window.addEventListener("pagehide",e=>{
  if(e.persisted)return;
  persistDraft();
  if(owner)fetch("/api/generic/close",{method:"POST",headers:{"X-Workspace":owner,"Content-Type":"application/json"},body:"{}",keepalive:true}).catch(()=>{});
});
function promptUnsaved(reasonText) {
  if (!hasUnsavedReviews()) return Promise.resolve("proceed");
  const dlg = $("unsavedDialog");
  const count = Object.keys(view.project.reviews).length;
  I18N.set($("unsavedMessage"),"You have " + count + " unsaved review" + (count > 1 ? "s" : "") + ". " + reasonText);
  const canSave = Boolean(view?.project && !stale);
  persistDraft();
  $("unsavedSave").hidden = !canSave;
  $("unsavedHint").hidden = canSave;
  I18N.set($("unsavedHint"),canSave ? "" : "Current snapshot is historical/stale and cannot be exported. Cancel to keep reviewing or continue to archive prior reviews as read-only history.");
  return new Promise(resolve => {
    const finish = outcome => {
      dlg.oncancel = null;
      $("unsavedSave").onclick = null;
      $("unsavedContinue").onclick = null;
      $("unsavedCancel").onclick = null;
      if (dlg.open) dlg.close();
      resolve(outcome);
    };
    dlg.oncancel = e => { e.preventDefault(); finish("cancel"); };
    $("unsavedCancel").onclick = () => finish("cancel");
    $("unsavedContinue").onclick = () => finish("proceed");
    $("unsavedSave").onclick = async () => {
      try {
        await download("project");
        finish("proceed");
      } catch (e) {
        message(e.message, true);
        finish("cancel");
      }
    };
    dlg.showModal();
  });
}
function node(parent, tag, text, raw=false) {
  const x = document.createElement(tag);
  if (text !== undefined) { if (raw || tag==="pre") x.textContent = text; else I18N.set(x,text); }
  parent.append(x);
  return x;
}
function details(parent, text, raw=false) {
  const x = node(parent,"details");
  node(x,"summary",text,raw);
  return x;
}
function dump(parent, title, data) {
  node(details(parent,title),"pre",JSON.stringify(data,null,2));
}
function input(parent, title, value="", type="text") {
  const label = node(parent,"label",title+" ");
  const x = node(label,type==="textarea" ? type : Array.isArray(type) ? "select" : "input");
  if (Array.isArray(type)) for (const v of type) {
    const opt=new Option(v,v); x.add(opt);
    // Layer and field pickers contain actual source values. Translate only UI enums.
    if (["Declared type","Method","Parse numbers","Mapping","Workflow status"].includes(title)) I18N.set(opt,v);
  }
  else if (type !== "textarea") x.type = type;
  if (type==="checkbox") x.checked = value;
  else x.value = value ?? "";
  if (type==="number") x.step = "any";
  return x;
}
// Real file input retains upload, keyboard and native dialog semantics; only its
// browser-localized chrome is visually replaced. Filenames are raw source data.
const fileChooserNames=new WeakMap();
function syncFileChooser(file) {
  const name=fileChooserNames.get(file); if(!name)return;
  if(file.files?.length) {name.textContent=file.files[0].name;name.title=file.files[0].name;}
  else {I18N.set(name,"No file selected");name.removeAttribute("title");}
}
function enhanceFileChooser(file,buttonText,accessibleLabel) {
  const label=file.parentElement;
  const wrapper=node(label,"span");wrapper.className="file-control";
  file.classList.add("file-input-native");wrapper.append(file);
  I18N.attr(file,"aria-label",accessibleLabel);
  const button=node(wrapper,"span",buttonText);button.className="file-button";button.setAttribute("aria-hidden","true");
  const name=node(wrapper,"span");name.className="file-name";name.setAttribute("aria-live","polite");
  fileChooserNames.set(file,name);syncFileChooser(file);
  file.addEventListener("change",()=>syncFileChooser(file));
}
function showWelcomeEvidence() {
  const panel=$("side");panel.replaceChildren();
  node(panel,"h2","When is this useful?");
  for(const [heading,body] of [
    ["Use it for","Comparing two polygon inventories in the same area, e.g. building footprints, before integrating or interpreting them."],
    ["What it gives you","A recorded review of spatial candidates, field readiness and unresolved cases, with source-bound project and GIS exports."],
    ["Why not QGIS or code?","QGIS, scripts and Codex can perform these calculations. This workbench packages the review steps, decisions and reproducible evidence in one place. It does not replace them."],
    ["Not for","General GIS editing, automatic entity matching or proving that a source is complete. Compare declared definitions; do not infer identity or accuracy from overlap."],
  ]) {
    const important=heading==="Not for";
    const area=node(panel,important?"section":"details");area.className="welcome-side-item";
    node(area,important?"h3":"summary",heading);node(area,"p",body);
  }
}
function showMapEmptyStatus(text) {
  $("empty").hidden=false;$("welcome").hidden=true;$("mapEmptyStatus").hidden=false;
  I18N.set($("mapEmptyStatus"),text);
}
function message(text,warning=false) {
  const translated=typeof text==="string"?I18N.translate(text):null;
  I18N.set($("message"),warning && typeof text==="string" && translated===text ? I18N.pair(text,"操作提示（原始诊断）："+text) : text);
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
  const oldScreen=screen;
  screen = name;
  for (const key of ["import","explore","compare","deliver"]) $(key).setAttribute("aria-current",key===name);
  $("sources").hidden = name!=="import";
  $("settings").hidden = !["explore","compare"].includes(name) || !view?.explore;
  $("delivery").hidden = name!=="deliver";
  $("candidates").hidden = !view?.project || name==="explore" || (name==="import" && stale==="Source changed");
  $("locate").hidden = !selected || name==="explore";
  $("reviewOverview").hidden = !view?.project || name!=="compare";
  $("workflowGuide").hidden = !view?.project || name!=="compare";
  $("versionPanel").hidden = !view?.project || name!=="compare" || Boolean(stale);
  $("reviewOverlayLabel").hidden = !view?.project || name==="explore";
  $("mapReviewLegend").hidden = !view?.project || name!=="compare" || Boolean(stale) || !view?.map?.bounds;
  $("fitFiltered").hidden = !view?.project || name!=="compare";
  $("focusMap").hidden = !view?.project || name!=="compare";
  if (name!=="compare") setMapFocus(false);
  else if(oldScreen!=="compare"&&view?.project&&!stale)setMapFocus(true);
  $("rebind").hidden = !savedText;
  if (name==="import" && !view?.project) {
    showWelcomeEvidence();
  }
  window.thresholdSensitivity?.sync();
  if (map) map.drawSoon();
}
function invalidate(reason) {
  clearVersion(false);$("versionPanel").hidden=true;
  window.thresholdSensitivity?.invalidate();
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
  message("Historical only · "+reason+" · recompute before review or export",true);updateDraftBanner();
  if (screen!=="explore") evidence();
  if (screen==="import" && reason==="Source changed") $("candidates").hidden=true;
  renderReviewOverview(view.project.snapshot.result.cases);
  renderMapReviewLegend();
  window.thresholdSensitivity?.sync();
  map?.drawSoon();
}
function importBox(slot,i) {
  const box = node($("uploads"),"div");
  box.className = "card";
  node(box,"h3",i?"Comparison":"Primary");
  const file = input(box,"Choose file","","file");
  file.accept = ".geojson,.json,.gpkg";
  enhanceFileChooser(file,"Choose file…",i?"Choose comparison file":"Choose primary file");
  const config = node(box,"div"), status = node(box,"p");
  file.onchange = async () => {
    if (!file.files.length) return;
    if ((await promptUnsaved("Replacing a source layer will start a new snapshot; prior reviews will stay historical only.")) === "cancel") {
      file.value = "";syncFileChooser(file);
      return;
    }
    return run(async()=>{
      if (autoDemoObjective && $("objective").value===DEMO_OBJECTIVE) $("objective").value="";
      autoDemoObjective=false;
      invalidate("Source changed");
      loaded.delete(slot);
      config.replaceChildren();
      status.replaceChildren();
      $("demo").hidden=true;
      if(!view?.map?.bounds) showMapEmptyStatus("Open both polygon layers, then click Check spatial correspondence.");
      await projectOwnerReady;
      if(!owner)throw Error("Polygon workspace unavailable. Reopen this tab after saving your work.");
      const f = file.files[0];
      const staged = await api("stage?role="+slot+"&name="+encodeURIComponent(f.name),f);
      const layers = staged.layers.filter(l=>l.supported).map(l=>l.name);
      if (!layers.length) throw Error("No supported polygon layer");
      const layer = input(config,"Layer",layers[0],layers);
      const crs = input(config,"CRS override if required");
      I18N.attr(crs,"placeholder","Use source CRS");
      node(config,"button","Open layer").onclick = () => run(async()=>{
        const result = await api("open",{role:slot,token:staged.token,layer:layer.value,crs:crs.value.trim()});
        loaded.add(slot);
        demoSlots.delete(slot);
        config.replaceChildren();
        const en=[result.source.layer,result.source.source_crs,result.source.count+" imported",...Object.entries(result.validity).map(([k,v])=>v+" "+k)].join(" · ");
        const zh=[result.source.layer,result.source.source_crs,`已导入 ${result.source.count} 个`,...Object.entries(result.validity).map(([k,v])=>`${v} 个${I18N.code(k)}`)].join(" · ");
        I18N.set(status,I18N.pair(en,zh));
        dump(status,"Source identity",result.source);
        message(demoSlots.size===1?"Replace the remaining synthetic layer before comparing your own data":loaded.size===2?"Ready to check spatial correspondence, explore fields, or rebind a project":"Open the second layer");
      });
      message("Check the layer and CRS, then open it");
    });
  };
}
function names(role) { return view.explore.profiles[role].map(p=>p.identity.field); }
function syncAoiUi() {
  const mode = activeAoi ? "explicit" : $("aoiMode").value;
  if (activeAoi) $("aoiMode").value = "explicit";
  $("aoiControls").hidden = mode !== "explicit";
  I18N.set($("aoiStatus"),activeAoi
    ? I18N.pair(activeAoi.source_name + " (" + activeAoi.mode + ") · " + activeAoi.crs + " (" + activeAoi.crs_units + ") · " +
      activeAoi.sha256.slice(0, 12) + " · positive-area full geometry", `${activeAoi.source_name}（${I18N.code(activeAoi.mode)}）· ${activeAoi.crs} (${activeAoi.crs_units}) · ${activeAoi.sha256.slice(0,12)} · 正面积相交，保留完整几何`)
    : "No AOI loaded · All sources active");
}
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
  activeAoi = config?.aoi ? JSON.parse(JSON.stringify(config.aoi)) : null;
  $("aoiMode").value = activeAoi ? "explicit" : "all_sources";
  syncAoiUi();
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
  u.setAttribute("list","unitRegistry");
  v.setAttribute("list","unitRegistry");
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
    I18N.set(box.firstChild,I18N.pair((a.value||"Primary")+" ↔ "+(b.value||"Comparison")+" · "+confirm.value, (a.value||"主图层")+" ↔ "+(b.value||"对比图层")+" · "+I18N.code(confirm.value)));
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
  const builtRows = rows.map(read=>read());
  let objective = $("objective").value;
  if (!objective.trim() && builtRows.length === 0) {
    objective = DEFAULT_GEOM_OBJECTIVE;
    $("objective").value = objective;
  }
  const req = {objective,rows:builtRows,
    scopes:Object.fromEntries(roles.map(r=>{
      const [a,b]=scopes[r]||[];
      return [r,a?.value?{mode:"filter",field:a.value,value:b.value}:{mode:"all"}];
    })), rule:Object.fromEntries(Object.keys(defaults).map(k=>[k,$(k)?Number($(k).value):defaults[k]]))};
  if (activeAoi) req.aoi = activeAoi;
  return req;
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
        const types=Object.keys(field.inferred.candidates);
        const d=details(list,I18N.pair(name+" · "+types.join(", "), name+" · "+types.map(I18N.code).join("、")));
        const c=field.scoped.counts;
        node(d,"p",c.present+" present · "+(c.null+c.absent+c.blank)+" missing · "+(c.invalid+c.nonfinite)+" invalid");
        const units=Object.keys(field.inferred.units), ambiguity=field.inferred.ambiguity;
        node(d,"p",I18N.pair("Unit hints: "+(units.join(", ")||"none")+" · "+(ambiguity.join(", ")||"No ambiguity flagged"),
          "单位提示："+(units.join("、")||"无")+" · "+(ambiguity.map(I18N.code).join("、")||"未标记歧义")));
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
// Presentation-only orientation, kept outside the analytical snapshot and exports.
let localReference=null, locationTimer=null, locationKey="", locationGeneration=0;
function clearReference() {
  localReference=null;delete $("canvas").dataset.referenceFeatures;
  $("referenceFile").value="";syncFileChooser($("referenceFile"));
  $("referenceVisible").checked=false;$("referenceVisible").disabled=true;
  $("referenceClear").disabled=true;$("referenceCredit").hidden=true;
  I18N.set($("referenceStatus"),"No reference loaded");map?.drawSoon();
}
function referenceOverlap(reference, bounds) {
  if(!bounds)return false;
  const [x0,y0,x1,y1]=bounds;
  const inBox=([x,y])=>x>=x0&&x<=x1&&y>=y0&&y<=y1;
  return reference.points.some(p=>inBox(p.xy))||reference.lines.some(l=>l.xy.some(inBox)||l.xy.slice(1).some((p,i)=>{
    const q=l.xy[i];return Math.min(p[0],q[0])<=x1&&Math.max(p[0],q[0])>=x0&&Math.min(p[1],q[1])<=y1&&Math.max(p[1],q[1])>=y0;
  }));
}
function referenceStatus() {
  const r=localReference;
  if(!r)return;
  const inside=referenceOverlap(r,view?.map?.bounds);
  I18N.set($("referenceStatus"),I18N.pair(r.feature_count+" features · "+(inside?"context only":"outside current study extent (check area)"),
    r.feature_count+" 个要素 · "+(inside?"仅供定位":"当前研究范围外（请核对区域）")));
  $("referenceCredit").hidden=!$("referenceVisible").checked;
}
function drawReference(m) {
  if(!localReference||!$("referenceVisible").checked||localReference.analysis_crs!==m.data.analysis_crs)return;
  const {ctx}=m,{width,height}=m.size(),scale=m.camera.scale;
  ctx.save();
  // Projected world coordinates; the source polygons and reference share the exact same LAEA.
  const roads=new Path2D();
  for(const l of localReference.lines)m.trace(roads,l.xy,false);
  m.stroke(roads,"#baa89a",5.5);m.stroke(roads,"#fff8e9",3.6);
  const dots=new Path2D();
  for(const p of localReference.points){dots.moveTo(p.xy[0]+3/scale,p.xy[1]);dots.arc(p.xy[0],p.xy[1],3/scale,0,Math.PI*2);}
  m.stroke(dots,"#8b6d42",1.1,[],"#fff8e9");
  ctx.restore();ctx.save();ctx.resetTransform();
  const density=m.canvas.width/width;ctx.scale(density,density);
  ctx.font="11px Segoe UI, sans-serif";ctx.textAlign="center";ctx.textBaseline="middle";
  const occupied=[], names=new Set();
  function label(name,x,y){
    if(!name||names.has(name)||x<20||y<13||x>width-20||y>height-13)return;
    const w=ctx.measureText(name).width+8, b=[x-w/2,y-8,x+w/2,y+8];
    if(b[0]<2||b[2]>width-2||occupied.some(a=>a[0]<b[2]&&b[0]<a[2]&&a[1]<b[3]&&b[1]<a[3]))return;
    occupied.push(b);names.add(name);ctx.lineWidth=3.5;ctx.strokeStyle="#fffef8";ctx.strokeText(name,x,y);ctx.fillStyle="#655446";ctx.fillText(name,x,y);
  }
  // Prefer one readable label per road name and avoid labels drawn on top of others.
  for(const line of localReference.lines){
    if(!line.name||names.has(line.name))continue;
    let best=null, length=0;
    for(let i=1;i<line.xy.length;i++){
      const a=m.pixelAt(...line.xy[i-1]),b=m.pixelAt(...line.xy[i]);
      const x=(a[0]+b[0])/2,y=(a[1]+b[1])/2,d=Math.hypot(a[0]-b[0],a[1]-b[1]);
      if(x>15&&x<width-15&&y>12&&y<height-12&&d>length){best=[x,y];length=d;}
    }
    if(best&&length>20)label(line.name,...best);
  }
  for(const p of localReference.points){const [x,y]=m.pixelAt(...p.xy);label(p.name,x,y-10);}
  ctx.restore();
  m.canvas.dataset.referenceFeatures=localReference.feature_count;
}
function scheduleMapLocation(){
  if(!map?.camera||!view?.map?.bounds||!view.map.analysis_crs)return;
  const {x,y,scale}=map.camera,{width,height}=map.size();
  const key=[view.map.analysis_crs,x.toFixed(2),y.toFixed(2),scale.toFixed(4),Math.round(width),Math.round(height)].join("|");
  if(key===locationKey)return;
  locationKey=key;const generation=++locationGeneration;
  clearTimeout(locationTimer);$("openOsmLocation").hidden=$("externalPrivacy").hidden=true;
  locationTimer=setTimeout(async()=>{
    try{
      const b=[x-width/(2*scale),y-height/(2*scale),x+width/(2*scale),y+height/(2*scale)];
      const {location:l}=await api("context_location",{centre:[x,y],bounds:b});
      if(generation!==locationGeneration)return;
      if(l.analysis_crs!==view?.map?.analysis_crs)return;
      const lon=l.centre[0],lat=l.centre[1],ext=l.bounds.map(v=>v.toFixed(5));
      const zoom=Math.max(2,Math.min(19,Math.round(Math.log2(156543.03392*Math.cos(lat*Math.PI/180)*scale))));
      const msg="("+lon.toFixed(5)+", "+lat.toFixed(5)+")";
      I18N.set($("mapLocation"),I18N.pair("Centre lon, lat "+msg+" · view W,S,E,N "+ext.join(", "),"中心经度、纬度 "+msg+" · 视域（西、南、东、北） "+ext.join(", ")));
      I18N.attr($("openOsmLocation"),"title",I18N.pair("External site: shares selected map location and your IP", "外部网站：将提供所选地图位置与您的 IP"));
      $("openOsmLocation").href="https://www.openstreetmap.org/?mlat="+lat.toFixed(5)+"&mlon="+lon.toFixed(5)+"#map="+zoom+"/"+lat.toFixed(5)+"/"+lon.toFixed(5);
      $("openOsmLocation").hidden=$("externalPrivacy").hidden=false;
    }catch(_){if(generation===locationGeneration){I18N.set($("mapLocation"),"Map location unavailable for this view");$("openOsmLocation").hidden=$("externalPrivacy").hidden=true;}}
  },125);
}
function draw() {
  I18N.set($("mapTitle"),view.map?"Spatial review map":"Rebind sources");
  I18N.attr($("canvas"),"aria-label",I18N.pair("Local footprint map. Arrow keys pan, plus/minus zoom, Home fits all. Use the case list to select features.","本地轮廓地图。方向键平移，加减键缩放，Home 适配全图；可通过案例列表选择要素。"));
  $("canvas").hidden=$("tools").hidden=$("geoContext").hidden=!view.map?.bounds;
  $("empty").hidden=!!view.map?.bounds;
  if (!view.map?.bounds) {
    locationKey="";locationGeneration++;clearTimeout(locationTimer);$("openOsmLocation").hidden=$("externalPrivacy").hidden=true;clearReference();
    showMapEmptyStatus(stale?"Historical evidence · rebind original files to restore map":"No eligible footprints");
    return;
  }
  if(localReference && localReference.analysis_crs!==view.map.analysis_crs)clearReference();
  if(localReference)referenceStatus();
  locationKey="";locationGeneration++;clearTimeout(locationTimer);
  I18N.set($("mapLocation"),"Locating map centre locally...");$("openOsmLocation").hidden=$("externalPrivacy").hidden=true;
  if (map) map.setData(view.map);
  else map=new FootprintMap({data:view.map,stage:$("stage"),canvas:$("canvas"),
    keyboard:true,renderScale:(m,pixels)=>{$("scale").textContent=m+" m";$("scale").style.width=Math.min(105,pixels)+"px";scheduleMapLocation();},drawReference,
    enabled:s=>$(s).checked,active:()=>window.thresholdSensitivity?.overlay()??reviewOverlay(),
    inspected:()=>window.thresholdSensitivity?.active()?[]:members(),onMove:()=>{},
    colors:{review:{color:"#986600"},
      relation_no_candidate:{color:"#c83c52",dashBySource:true,fill:"32",width:2.1},
      relation_complex:{color:"#b56b09",dashBySource:true,fill:"36",width:2.1},
      relation_one_to_one_cue:{color:"#7651a8",dashBySource:true,fill:"24",width:1.9},
      relation_one_to_one_no_cue:{color:"#397b72",dashBySource:true,fill:"12",width:1.25},
      sens_added:{color:"#087c78"},sens_removed:{color:"#b74b26"},
      sens_mixed:{color:"#8253a6"},sens_relation_changed:{color:"#aa7b09"},sens_competition_changed:{color:"#aa7b09"}},
    baseStyles:{alkis:{color:"#658174",fill:"#86a39822"},osm:{color:"#4d789d"}},
    onHits:hits=>{
      if(window.thresholdSensitivity?.active()){window.thresholdSensitivity.selectHit(hits);return;}
      const ids=[...new Set(hits.map(h=>view.map.features[h.source][h.id].case))].filter(Boolean);
      if (ids.length) {
        const eligible=new Set(filteredCases().map(c=>c.id)),inFilter=ids.filter(id=>eligible.has(id)),pick=inFilter.length?inFilter:ids;
        choose(pick[(pick.indexOf(selected)+1)%pick.length]);
      }
    }});
  renderMapReviewLegend();
  map.drawSoon();
}
function locateCase(zoom=false) {
  if (!selected || !view?.map || !map) return;
  const boxes = members().map(m=>map.shapes[m.source]?.get(m.uid)?.bounds).filter(Boolean);
  if (!boxes.length) return;
  const box = [0,1,2,3].map(i=>boxes.reduce((v,b)=>(i<2?Math.min:Math.max)(v,b[i]),boxes[0][i]));
  if (zoom) map.fit(box);
  else map.locate(box);
}
function renderQualitySummary(parent, summary) {
  const sp = summary.spatial_summary;
  const attr = summary.attribute_comparison;
  const box = node(parent, "div");
  box.className = "summary-box";
  node(box, "h3", "Spatial correspondence summary");
  if (sp) {
    const grid = node(box, "div");
    grid.className = "summary-grid";
    const cards = [
      ["Threshold candidate pairs", sp.pairs.threshold_candidates + " of " + sp.pairs.positive_area + " pos-area (" + sp.pairs.raw_intersecting + " raw)"],
      ["Candidate components", sp.components.total_with_candidates + " (1:1 " + sp.components.one_to_one + " · 1:N " + sp.components.one_to_many + " · N:1 " + sp.components.many_to_one + " · N:N " + sp.components.ambiguous_many_to_many + ")"],
      ["No-candidate records", sp.cases.no_candidate_records + " (Primary " + sp.layers.primary.no_candidate + " · Comp " + sp.layers.comparison.no_candidate + ")"],
      ["Total review cases", sp.cases.total + " (" + sp.components.weak_overlap_one_to_one + " weak 1:1 · " + sp.components.competing_below_threshold + " competing)"],
    ];
    for (const [k, v] of cards) {
      const c = node(grid, "div");
      c.className = "summary-card";
      node(c, "small", k);
      node(c, "b", v);
    }
    for (const [role, label] of [["primary", "Primary"], ["comparison", "Comparison"]]) {
      const ly = sp.layers[role];
      const excl = Object.entries(ly.exclusions).map(([k, v]) => k + ": " + v).join(", ");
      const aoiExtra = sp.aoi ? " · " + ly.crosses_aoi_boundary + " crossing AOI boundary" : "";
      const en=label + ": " + ly.imported + " imported · " + ly.valid_geometry + " valid · " +
        ly.in_scope + " in scope" + (ly.excluded_total ? " (" + ly.excluded_total + " excluded: " + excl + ")" : "") +
        aoiExtra + " · " + ly.in_candidate_components + " in threshold candidates (" + pct(ly.threshold_correspondence_rate) + ") · " +
        ly.in_one_to_one + " in 1:1 (" + pct(ly.one_to_one_rate) + ") · " + ly.no_candidate + " no candidate";
      const exclusions=Object.entries(ly.exclusions).map(([k,v])=>I18N.code(k)+"："+v).join("、");
      const zh=`${I18N.code(label)}：已导入 ${ly.imported} · 几何有效 ${ly.valid_geometry} · 范围内 ${ly.in_scope}${ly.excluded_total ? `（排除 ${ly.excluded_total}：${exclusions}）`:""}${sp.aoi?` · 跨 AOI 边界 ${ly.crosses_aoi_boundary}`:""} · 阈值候选要素 ${ly.in_candidate_components} (${pct(ly.threshold_correspondence_rate)}) · 一对一 ${ly.in_one_to_one} (${pct(ly.one_to_one_rate)}) · 无候选 ${ly.no_candidate}`;
      node(box,"p",I18N.pair(en,zh));
    }
    if (sp.aoi) {
      node(box, "p", I18N.pair("Common study area (AOI): " + sp.aoi.source_name + " (" + sp.aoi.mode + ") · " +
        sp.aoi.crs + " (" + sp.aoi.crs_units + ") · " + sp.aoi.area_m2 + " m² · " +
        (sp.components.crosses_aoi_boundary || 0) + " boundary-crossing case(s) · full geometries preserved.",
        `共同研究区域（AOI）：${sp.aoi.source_name}（${I18N.code(sp.aoi.mode)}）· ${sp.aoi.crs} (${sp.aoi.crs_units}) · ${sp.aoi.area_m2} m² · ${sp.components.crosses_aoi_boundary||0} 个跨界案例 · 保留完整几何。`));
    }
  }
  const attrLine = attr && attr.mapping_count === 0
    ? "Attribute comparison: Geometry-only mode (0 mappings · 0 evaluations · disagreement rate N/A, not 0%)."
    : "Attribute comparison: " + summary.overall.comparable + " comparable of " + summary.overall.evaluations +
      " evaluations · disagreements " + summary.overall.disagreements +
      " (" + (summary.overall.disagreement_rate === null ? "N/A" : pct(summary.overall.disagreement_rate)) + ").";
  node(box, "p", attrLine);
  node(box, "small", "Geometric overlap does not establish entity identity. Threshold correspondence proportions are not entity match accuracy. Features outside the AOI, no-candidate records, and coverage differences are not proof of missing data.");
}
function filteredCases() {
  return view?.project ? orderCases(view.project.snapshot.result.cases.filter(matchesFilter)) : [];
}
function isUnresolved(c) {
  const state=view.project.reviews[c.id]?.state;
  return !state || state==="Needs investigation";
}
// This is an explicit work queue, not a model score: first unresolved, then
// structural relationships, no candidate, weak overlap, competing alternatives.
function currentTriage(){return ReviewTriage.build(view.project.snapshot.result);}
function orderCases(all) {
  if($("queueOrder").value!=="cues")return all;
  const index=currentTriage();
  return [...all].sort((a,b)=>Number(!isUnresolved(a))-Number(!isUnresolved(b))||ReviewTriage.rank(index,a)-ReviewTriage.rank(index,b));
}
function triageSelect(group){
  if(stale)return;
  $("filterRelation").value=group;$("filterReview").value="all";$("find").value="";$("queueOrder").value="cues";
  cases(true);
  const visible=filteredCases(),target=visible.find(isUnresolved)||visible[0];
  if(target)choose(target.id,{pan:true});
  $("triageFacets").querySelector('[data-triage="'+group+'"]')?.focus({preventScroll:true});
}
function renderTriage(){
  const box=$("reviewTriage"),p=view?.project;
  if(!p||screen!=="compare"||stale){box.hidden=true;return}
  box.hidden=false;
  const index=currentTriage(),all=p.snapshot.result.cases,progress=ReviewTriage.summary(index,all,p.reviews),filtered=filteredCases(),pending=filtered.filter(isUnresolved);
  const completed=progress.total-progress.pending;
  I18N.set($("triageProgress"),I18N.pair(completed+"/"+progress.total+" closed · "+progress.pending+" pending ("+progress.investigation+" investigating) · "+pending.length+" in filter",
     completed+"/"+progress.total+" 已结项 · "+progress.pending+" 待处理（"+progress.investigation+" 需调查）· 筛选内 "+pending.length));
  $("triageProgress").dataset.total=progress.total;$("triageProgress").dataset.pending=progress.pending;
  $("triageProgress").dataset.closed=completed;$("triageProgress").dataset.investigation=progress.investigation;
  $("triageNext").disabled=!pending.some(c=>c.id!==selected);
  $("triageNext").onclick=()=>{if(stale)return;$("queueOrder").value="cues";cases(false);moveUnresolved(1);};
  I18N.attr($("triageNext"),"aria-label",I18N.pair("Next pending case in current filter","当前筛选内下一待处理案例"));
  const grid=$("triageFacets"),active=document.activeElement?.dataset.triage;
  grid.replaceChildren();
  for(const [id,en,zh] of ReviewTriage.groups){
    const counts=progress.counts[id],b=node(grid,"button");b.type="button";b.dataset.triage=id;b.dataset.total=counts.total;b.dataset.pending=counts.pending;
    b.setAttribute("aria-pressed",String($("filterRelation").value===id));b.disabled=!counts.total;
    let marker=counts.pending+"/"+counts.total;
    if(id.startsWith("triage_attribute")||id==="triage_difference"){
      if(index.confirmedCount===0)marker="—";
      else if(id==="triage_difference"&&index.comparableCount===0)marker="—";
    }
    node(b,"b",marker,true);node(b,"span",I18N.pair(en,zh));
    I18N.attr(b,"aria-label",I18N.pair(en+": "+(marker==="—"?"not evaluated":counts.pending+" pending of "+counts.total),zh+"："+(marker==="—"?"未评估":counts.pending+"/"+counts.total+" 待处理")));
    b.onclick=()=>triageSelect(id);
  }
  const attrs=index.mappingCount===0?I18N.pair("No attribute mapping","未配置属性映射"):index.confirmedCount===0?I18N.pair("Attribute mapping not confirmed","属性映射未确认"):index.comparableCount===0?I18N.pair("No comparable attribute facts","无可比属性事实"):I18N.pair("Declared attribute facts only","仅已声明的属性事实");
  I18N.set($("triageLimit"),I18N.pair("Pending/total · groups overlap · cues ≠ errors · "+attrs.en, "待处理/总数 · 分组可重叠 · 线索 ≠ 错误 · "+attrs.zh));
  if(active)grid.querySelector('[data-triage="'+active+'"]')?.focus({preventScroll:true});
}
function updateQueue(filtered=filteredCases()){
  const undone=filtered.filter(isUnresolved);
  const position=filtered.findIndex(c=>c.id===selected);
  I18N.set($("queueProgress"),I18N.pair(
    (position<0?"":(position+1)+"/"+filtered.length+" · ")+undone.length+" unresolved in filter",
    (position<0?"":(position+1)+"/"+filtered.length+" · ")+undone.length+" 项筛选内待处理"));
  for (const id of ["prevUnresolved","nextUnresolved"]) $(id).disabled=Boolean(stale)||!undone.some(c=>c.id!==selected);
}
function moveUnresolved(direction){
  if(stale)return;
  const all=filteredCases(), n=all.length;
  const index=all.findIndex(c=>c.id===selected);
  if(!n)return;
  const start=index<0?(direction>0?-1:0):index;
  for(let offset=1;offset<=n;offset++){
    const c=all[(start+direction*offset+n*2)%n];
    if(c.id!==selected && isUnresolved(c)){choose(c.id,{pan:true});return;}
  }
}
function syncListNotice(filtered) {
  if (!selected) {
    $("listNotice").hidden = true;
    return;
  }
  const inFiltered = filtered.some(c => c.id === selected);
  $("listNotice").hidden = inFiltered;
  if (!inFiltered) {
    I18N.set($("listNoticeText"),"Selected case " + selected + " is excluded by the current filter.");
  }
}
function choose(id, {pan=false}={}) {
  selected=id;
  view.project.selected=id;
  page("compare"); evidence();
  const filtered = filteredCases();
  const idx = filtered.findIndex(c => c.id === id);
  if (idx === -1) {
    syncListNotice(filtered);
    for (const b of $("list").children) b.setAttribute("aria-current", false);
  } else {
    $("listNotice").hidden = true;
    if (idx < listOffset || idx >= listOffset + PAGE_SIZE) {
      listOffset = Math.floor(idx / PAGE_SIZE) * PAGE_SIZE;
      cases(false);
    }
    let foundBtn = null;
    for (const b of $("list").children) {
      const active = b.dataset.id===id;
      b.setAttribute("aria-current",active);
      if (active) foundBtn = b;
    }
    if (foundBtn) {
      // Scroll the queue only, never the outer page or map due to a map hit.
      const list=$("list"), lb=list.getBoundingClientRect(), bb=foundBtn.getBoundingClientRect();
      if(bb.top<lb.top)list.scrollTop-=lb.top-bb.top;
      else if(bb.bottom>lb.bottom)list.scrollTop+=bb.bottom-lb.bottom;
    }
  }
  if (pan) locateCase(false);
  updateQueue(filtered);
  renderReviewGuide();renderTriage();
}
function isSpatialReviewCue(c) {
  return c.relation !== "one_to_one" || c.warnings.includes("weak_overlap") || c.warnings.includes("competing_below_threshold");
}
// The four display classes are a disjoint partition of cases, not error severity.
const relationMapClasses=[
  ["no_candidate","No candidate","无候选","#c83c52"],
  ["complex","Complex","复杂关系","#b56b09"],
  ["one_to_one_cue","1:1 cue","1:1 有提示","#7651a8"],
  ["one_to_one_no_cue","1:1 no cue","1:1 无提示","#397b72"]
];
function mapRelation(c) {
  return c.relation==="no_candidate"?"no_candidate":c.relation!=="one_to_one"?"complex":isSpatialReviewCue(c)?"one_to_one_cue":"one_to_one_no_cue";
}
function mapMembersBounds(list) {
  if(!map)return null;
  const boxes=[];
  for(const c of list)for(const slot of slots)if($(slot).checked)for(const id of c.members[slot]||[]){
    const box=map.shapes[slot]?.get(id)?.bounds;if(box)boxes.push(box);
  }
  return boxes.length?[0,1,2,3].map(i=>boxes.reduce((v,b)=>(i<2?Math.min:Math.max)(v,b[i]),boxes[0][i])):null;
}
function renderMapReviewLegend() {
  const box=$("mapReviewLegend");
  box.hidden=!view?.project||Boolean(stale)||screen!=="compare"||!view?.map?.bounds;
  if(box.hidden)return;
  const old=document.activeElement?.dataset.mapRelation;
  const all=view.project.snapshot.result.cases,filtered=filteredCases(),counts={};
  box.replaceChildren();box.dataset.colored=String($("reviewOverlay").checked);
  for(const [key,en,zh,color] of relationMapClasses){
    const shown=filtered.filter(c=>mapRelation(c)===key).length,total=all.filter(c=>mapRelation(c)===key).length;
    counts[key]={shown,total};
    const b=node(box,"button");b.type="button";b.className="map-class";b.dataset.mapRelation=key;
    b.dataset.total=total;b.dataset.filtered=shown;b.setAttribute("aria-pressed",$("filterRelation").value===key);
    b.disabled=!total;
    const sw=node(b,"span");sw.className="map-swatch "+key;sw.setAttribute("aria-hidden","true");sw.style.setProperty("--swatch",color);
    node(b,"span",I18N.pair(en,zh));node(b,"b",shown===total?String(total):shown+"/"+total);
    I18N.attr(b,"aria-label",I18N.pair(en+": "+shown+" of "+total+" cases; toggle relation filter",zh+"："+shown+"/"+total+" 个案例；切换关系筛选"));
    b.onclick=()=>{$("filterRelation").value=$("filterRelation").value===key?"all":key;cases(true);const visible=filteredCases();if(visible.length&&!visible.some(c=>c.id===selected))choose(visible[0].id);box.querySelector('[data-map-relation="'+key+'"]')?.focus({preventScroll:true});};
  }
  const hint=node(box,"small",I18N.pair(filtered.length+"/"+all.length+" cases · geometry cues only","案例 "+filtered.length+"/"+all.length+" · 仅几何线索"));hint.className="map-class-hint";
  $("canvas").dataset.relationCounts=JSON.stringify(counts);
  $("fitFiltered").disabled=!mapMembersBounds(filtered);
  if(old)box.querySelector('[data-map-relation="'+old+'"]')?.focus({preventScroll:true});
}
function reviewOverlay() {
  if(!view?.project||stale||screen!=="compare"||!$("reviewOverlay").checked)return [];
  return filteredCases().map(c=>({members:c.members,status:"relation_"+mapRelation(c)}));
}
function renderReviewOverview(all) {
  const box=$("reviewOverview");
  box.replaceChildren();
  const rev=view.project.reviews;
  const cards=[
    ["All cases",all.length,"all","all"],
    ["Spatial review cues",all.filter(isSpatialReviewCue).length,"anomalies","all"],
    ["No threshold candidate",all.filter(c=>c.relation==="no_candidate").length,"no_candidate","all"],
    ["Review recorded",all.filter(c=>Boolean(rev[c.id])).length,"all","reviewed"],
  ];
  for (const [label,count,relation,review] of cards) {
    const btn=node(box,"button"); btn.type="button"; btn.className="review-overview-card";
    btn.disabled=stale!=="";
    btn.setAttribute("aria-pressed",$("filterRelation").value===relation && $("filterReview").value===review && !$("find").value.trim());
    node(btn,"b",String(count)); node(btn,"span",label);
    btn.onclick=()=>{
      $("filterRelation").value=relation; $("filterReview").value=review; $("find").value="";
      $("queueOrder").value=relation==="anomalies"?"cues":"source";
      cases(true);
      const first=filteredCases()[0];
      if (first && !filteredCases().some(c=>c.id===selected)) choose(first.id,{pan:true});
      else if(first) locateCase(false);
    };
  }
  const note=node(box,"p",stale?"Historical results · recompute to resume review":I18N.pair("Review cues ≠ confirmed errors","复核线索 ≠ 已确认错误"));
  note.className="review-overview-note";
  renderReviewGuide();renderTriage();
}
function renderReviewGuide() {
  const p=view?.project;
  if (!p) return;
  const all=p.snapshot.result.cases, selectedCase=all.find(c=>c.id===selected), cues=all.filter(isSpatialReviewCue);
  const recorded=Boolean(selectedCase && !isUnresolved(selectedCase));
  const inspectingCue=Boolean(selectedCase && (isSpatialReviewCue(selectedCase)||ReviewTriage.matches(currentTriage(),selectedCase.id,"triage_all")) && $("filterRelation").value!=="all");
  const mode=stale?"historic":!all.length?"empty":cues.length&&!inspectingCue&&!recorded?"cues":recorded?"next":inspectingCue?"record":"noCues";
  const guidance={historic:"Historical evidence only. Rebind the original sources or recompute before reviewing.",empty:"No open case. Check the study area or scope.",cues:I18N.pair("Start with review cues.","先复核空间线索。"),record:I18N.pair("Inspect and record a decision.","检查候选并记录判断。"),next:I18N.pair("Review attributes or export.","核对属性或交付。"),noCues:I18N.pair("No cues ≠ equivalence.","无线索 ≠ 等价。")};
  I18N.set($("guideNote"),guidance[mode]);
  I18N.set($("guideSpatial"),mode==="cues"?"Open review cues":mode==="empty"?"Review setup":"Review current case");
  $("guideSpatial").disabled=Boolean(stale);$("guideAttributes").disabled=Boolean(stale)||!view.preflight;$("guideDeliver").disabled=Boolean(stale);
  $("guideSpatial").classList.toggle("guide-primary",["cues","record","noCues","empty"].includes(mode));
  $("guideAttributes").classList.toggle("guide-primary",mode==="next");
  $("guideSpatial").onclick=()=>{
    if(stale)return;
    if(mode==="cues") {$("filterRelation").value="anomalies";$("filterReview").value="all";$("find").value="";$("queueOrder").value="cues";cases(true);const ordered=filteredCases(),target=ordered.find(isUnresolved)||ordered[0];if(target){choose(target.id,{pan:true});locateCase(true);}}
    else if(mode==="empty") {setMapFocus(false);$("settings").scrollIntoView({block:"nearest"});$("aoiMode").focus();}
    else {const input=$("side").querySelector("select");if(input){input.scrollIntoView({block:"nearest"});input.focus();}}
  };
}
function setMapFocus(focus) {
  const main=document.querySelector("main");
  main.classList.toggle("map-focused",focus);
  $("focusMap").setAttribute("aria-pressed",focus);
  I18N.set($("focusMap"),focus?I18N.pair("Edit setup","编辑设置"):I18N.pair("Hide setup","收起设置"));
  map?.drawSoon();
}
function matchesFilter(c) {
  const rel = $("filterRelation").value;
  if (rel.startsWith("version_")) {
    const entry=versionIndex.get(c.id);if(!entry||!versionReport||stale||versionReport.current_snapshot_sha256!==view.project.snapshot.sha256)return false;
    if(rel==="version_review"?entry.status==="unchanged":entry.status!==rel.slice(8))return false;
  } else if (rel.startsWith("triage_")) {
    if(!ReviewTriage.matches(currentTriage(),c.id,rel))return false;
  } else if (rel === "anomalies") {
    if (!isSpatialReviewCue(c)) return false;
  } else if (["complex","one_to_one_cue","one_to_one_no_cue"].includes(rel)) {
    if(mapRelation(c)!==rel)return false;
  } else if (rel === "candidates") {
    if (c.relation === "no_candidate") return false;
  } else if (rel === "weak_overlap" || rel === "competing_below_threshold" || rel === "crosses_aoi_boundary") {
    if (!c.warnings.includes(rel)) return false;
  } else if (rel !== "all" && c.relation !== rel) {
    return false;
  }
  const rev = $("filterReview").value;
  const state = view.project.reviews[c.id]?.state || "";
  if (rev === "unresolved" && !isUnresolved(c)) return false;
  if (rev === "unreviewed" && state) return false;
  if (rev === "reviewed" && !state) return false;
  if (!["all","unresolved","unreviewed","reviewed"].includes(rev) && state !== rev) return false;
  const q = $("find").value.trim().toLowerCase();
  if (q) {
    const hay = (c.id + " " + c.relation + " " + c.warnings.join(" ") + " " + state + " " +
      c.members.alkis.join(" ") + " " + c.members.osm.join(" ")).toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}
function cases(resetPage=false) {
  for(const chip of $("versionChips").querySelectorAll("button"))chip.setAttribute("aria-pressed",String($("filterRelation").value==="version_"+chip.dataset.version));
  if (resetPage) listOffset = 0;
  const all=view.project.snapshot.result.cases;
  const filtered=orderCases(all.filter(matchesFilter));
  const maxOffset = Math.floor(Math.max(0, filtered.length - 1) / PAGE_SIZE) * PAGE_SIZE;
  listOffset = Math.max(0, Math.min(listOffset, maxOffset));
  const sp=view.project.snapshot.result.summary.spatial_summary;
  I18N.set($("count"),filtered.length===all.length
    ? (sp ? all.length+" cases ("+sp.components.total_with_candidates+" candidate groups · "+sp.cases.no_candidate_records+" unpaired records)" : all.length+" cases")
    : filtered.length+" of "+all.length+" cases");
  const visible = filtered.slice(listOffset, listOffset + PAGE_SIZE);
  const paginated = filtered.length > PAGE_SIZE;
  $("pager").hidden = !paginated;
  if (paginated) {
    const start = listOffset + 1, end = listOffset + visible.length;
    I18N.set($("pageInfo"),start + "–" + end + " of " + filtered.length);
    $("prevPage").disabled = listOffset === 0;
    $("nextPage").disabled = end >= filtered.length;
  }
  $("list").replaceChildren();
  for (const c of visible) {
    const b=node($("list"),"button");
    b.dataset.id=c.id;
    b.setAttribute("aria-current",selected===c.id);
    b.title=c.id;
    I18N.append(b,I18N.pair(compactKey(c.id)+" · "+c.relation.replaceAll("_"," "),compactKey(c.id)+" · "+I18N.code(c.relation.replaceAll("_"," "))));
    if (c.warnings.includes("weak_overlap")) {
      const t=node(b,"span","weak"); t.className="tag warn";
    }
    const rev=view.project.reviews[c.id];
    if (rev) {
      const t=node(b,"span",rev.state); t.className="tag done";
    }
    b.onclick=()=>choose(c.id,{pan:true});
  }
  syncListNotice(filtered);
  updateQueue(filtered);
  renderReviewOverview(all);
  renderMapReviewLegend();
  map?.drawSoon();
  if (screen === "deliver") updateExportCount();
}
function renderPreflightPanel(parent, pf) {
  if (!pf) return;
  const wrap = details(parent, "Attribute readiness · " +
    (stale
      ? "Stale preflight (" + stale + ")"
      : pf.summary.expected_comparable_evaluations > 0
        ? pf.summary.conditionally_comparable_mappings + " conditionally comparable (" + pf.summary.expected_comparable_evaluations + " evals)"
        : "0 comparable · N/A"));
  wrap.id = "preflightPanel";
  wrap.open = false;

  const box = node(wrap, "div");
  box.className = "summary-box";
  if (stale) {
    const warn = node(box, "strong", "Stale preflight (" + stale + ") · recompute before relying on readiness counts");
    warn.className = "hint";
  }
  node(box, "p", "Bound to snapshot " + view.project.snapshot.sha256.slice(0, 12) + " · Study area: " + pf.study_area +
    " · Preflight " + pf.binding.slice(0, 12));
  const dp = pf.denominators.primary, dc = pf.denominators.comparison;
  node(box, "p", "Denominators (Full / In scope / 1:1): Primary " +
    dp.full_layer + " / " + dp.in_scope + " / " + dp.one_to_one_candidates +
    " · Comparison " + dc.full_layer + " / " + dc.in_scope + " / " + dc.one_to_one_candidates);

  if (pf.summary.zero_comparable_notice) {
    const z = node(box, "p", pf.summary.zero_comparable_notice);
    z.className = "hint";
  }

  // 1. Configured mapping readiness cards
  if (pf.readiness.length) {
    node(box, "h3", "Configured mappings (" + pf.readiness.length + ")");
    for (const r of pf.readiness) {
      const card = node(box, "div");
      card.className = "preflight-card";
      const head = node(card, "strong", r.primary_field + " ↔ " + r.comparison_field + " ",true);
      const badge = node(head, "span", r.status_label);
      badge.className = "tag " + (r.status === "conditionally_comparable" ? "done"
        : (r.status === "incompatible" || r.status === "missing_field") ? "err" : "warn");
      const overlapText = r.expected_missing_and_invalid_overlap_1to1
        ? " · overlap missing+invalid: " + r.expected_missing_and_invalid_overlap_1to1
        : "";
      node(card, "p", "Expected comparable in 1:1: " + r.expected_evaluable_1to1 + " / " + r.total_1to1_candidates +
        " (present: " + r.potential_present_1to1 + " · missing: " + r.expected_missing_1to1 +
        " · invalid: " + r.expected_invalid_1to1 + overlapText + ")");
      if (r.unit_conversion) node(card, "p", r.unit_conversion);
      if (r.reasons.length) node(card, "p", "Reasons: " + r.reasons.join(", ").replaceAll("_", " "));
      if (r.needed_evidence.length) node(card, "p", "Needed evidence: " + r.needed_evidence.join(" | "));
      node(card, "small", r.disclaimer);
    }
  }

  // 2. Advisory candidate suggestions (never auto-confirmed)
  const suggBox = details(box, "Candidate field suggestions (" + pf.suggestions.length + " · advisory only)");
  if (!pf.suggestions.length) {
    node(suggBox, "p", "No candidate field pairings suggested across these two layers.");
  } else {
    for (const s of pf.suggestions) {
      const card = node(suggBox, "div");
      card.className = "preflight-card";
      node(card, "strong", s.primary_field + " ↔ " + s.comparison_field,true);
      node(card, "p", "Basis: " + s.reasons.join(", ") + " · Status: pending / unverified");
      node(card, "small", s.warning);
      if (!stale) {
        const btn = node(card, "button", "+ Add as pending draft");
        btn.type = "button";
        btn.onclick = () => {
          const isNum = s.reasons.some(x => x === "continuous" || x === "integer");
          pair({
            primary: {field: s.primary_field},
            comparison: {field: s.comparison_field},
            declared_type: s.reasons.includes("integer") ? "integer" : isNum ? "continuous" : "categorical",
            method: isNum ? "numeric" : "exact",
            units: {status: isNum ? "unknown" : "not_applicable", primary: null, comparison: null},
            parsing: "native",
            missing: {policy: "propagate", primary: [], comparison: []},
            provenance: {actor: "local researcher", evidence: ["Advisory preflight suggestion (unconfirmed)"]},
            confirmation: "pending",
            declaration: null,
          });
          invalidate("New mapping draft added");
          message("Added pending draft " + s.primary_field + " ↔ " + s.comparison_field + " · unconfirmed & unverified");
        };
      }
    }
  }

  // 3. AOI-aware field inventory with all 3 denominators
  for (const [role, label] of [["primary", "Primary"], ["comparison", "Comparison"]]) {
    const inv = details(box, label + " fields (" + pf.fields[role].length + " · AOI/scope aware)");
    const tbl = node(inv, "table");
    tbl.className = "preflight-table";
    const thead = node(tbl, "thead");
    const hr = node(thead, "tr");
    for (const h of ["Field", "Type / units", "Non-null (Full / Scope / 1:1)", "Range / Top categories"]) {
      node(hr, "th", h);
    }
    const tbody = node(tbl, "tbody");
    for (const f of pf.fields[role]) {
      const tr = node(tbody, "tr");
      const nameTd = node(tr, "td", f.field,true);
      if (f.unpaired_reason) {
        const t = node(nameTd, "span", "unpaired");
        t.className = "tag warn";
      }
      node(tr, "td", I18N.pair(f.inferred_types.join(", ") + (f.unit_hints.length ? " · hints: " + f.unit_hints.join(",") : ""),f.inferred_types.map(I18N.code).join("、") + (f.unit_hints.length ? " · 单位提示：" + f.unit_hints.join(",") : "")));
      const d = f.denominators;
      node(tr, "td", [d.full_layer, d.in_scope, d.one_to_one_candidates].map(x => pct(x.non_null_rate)).join(" / ") +
        " (miss " + d.in_scope.missing + ")");
      const detail = f.range
        ? "[" + f.range.min + ", " + f.range.max + "] (med " + f.range.median + ")"
        : f.top_categories.slice(0, 3).map(([v, n]) => String(v) + " (" + n + ")").join(", ") || "—";
      node(tr, "td",detail,!f.range);
    }
  }
  node(box, "small", I18N.pair(pf.summary.guardrails.join(" "),pf.summary.guardrails.map(I18N.translate).join(" ")));
}
function renderSelectedReview(panel, p, s, r) {
  if (!selected) return;
  const c=r.cases.find(x=>x.id===selected);
  node(panel,"h2",I18N.pair("Selected case · "+c.relation.replaceAll("_"," "),"选中案例 · "+I18N.code(c.relation.replaceAll("_"," "))));
  const identity=node(panel,"small",selected,true);identity.className="case-id";
  node(panel,"p",c.relation==="no_candidate"?I18N.pair("No candidate ≠ missing data","无候选 ≠ 数据缺失"):I18N.pair("Candidate ≠ verified identity","候选 ≠ 已核验身份"));
  const oldVersion=versionReport&&!stale&&versionIndex.get(c.id);
  if(oldVersion){
    const ref=details(panel,I18N.pair("Version: "+versionLabels[oldVersion.status][0],"版本："+versionLabels[oldVersion.status][1]));
    node(ref,"small",I18N.pair("Previous snapshot "+versionReport.previous_snapshot_sha256.slice(0,12)+" · reference only","旧快照 "+versionReport.previous_snapshot_sha256.slice(0,12)+" · 仅参考"));
    node(ref,"small",versionKeys(oldVersion.current_members),true);
    node(ref,"p",I18N.pair(oldVersion.reason.map(k=>versionReasons[k]?.[0]||k).join(" · "),oldVersion.reason.map(k=>versionReasons[k]?.[1]||k).join(" · ")));
    for(const rev of oldVersion.previous_reviews){node(ref,"strong",I18N.pair("Previous review (not transferred): "+rev.state,"旧复核（未迁移）："+I18N.translate(rev.state)));node(ref,"p",rev.note||"—",true);}
    if(!oldVersion.previous_reviews.length)node(ref,"small",I18N.pair("No previous note for this record group.","此记录组没有旧备注。"));
  }
  const cue=currentTriage().byCase.get(c.id);
  if(cue?.groups.size){
    const hint=node(panel,"div");hint.className="case-triage";hint.dataset.cueGroups=[...cue.groups].join(" ");
    for(const [id,en,zh] of ReviewTriage.groups.slice(1))if(cue.groups.has(id))node(hint,"span",I18N.pair(en,zh));
    if(c.relation==="no_candidate")node(hint,"small",cue.rejectedPositive?I18N.pair(cue.rejectedPositive+" positive intersections below threshold",cue.rejectedPositive+" 个正面积相交未达阈值"):
      cue.boundaryOnly?I18N.pair("Boundary contact only; no positive intersection","仅边界接触，无正面积相交"):I18N.pair("No recorded intersection; proximity not evaluated","无记录相交；未评估邻近关系"));
    if(cue.attribute.length){
      const reasonLabels={literal_difference:["Declared literal difference","已声明语义下字面差异"],outside_tolerance:["Outside declared tolerance","超出声明容差"],difference_no_tolerance:["Numeric difference; no tolerance","数值不同；未声明容差"],relative_unavailable:["Relative tolerance not evaluable","相对容差不可评估"],literal_unverified:["Literal difference; meanings unverified","字面不同；含义未核实"],not_comparable:["Not comparable under declarations","当前声明下不可比"]};
      const mapping=new Map(r.metadata.configuration.mapping.mappings.map(m=>[m.id,m]));
      for(const attention of cue.attribute.slice(0,3)){
        const row=mapping.get(attention.mapping_id),label=reasonLabels[attention.reason];
        if(row&&label){const line=node(hint,"small");node(line,"b",row.primary.field+" ↔ "+row.comparison.field,true);I18N.append(line,I18N.pair(" · "+label[0]," · "+label[1]));}
      }
      if(!stale){const button=node(hint,"button",I18N.pair("Inspect attribute evidence →","查看属性证据 →"));button.type="button";button.id="jumpAttributeEvidence";button.onclick=()=>{$("attributeFacts")?.scrollIntoView({block:"start"});$("attributeFacts")?.focus({preventScroll:true});};}
    }
  }
  if (c.warnings.length) node(panel,"strong",I18N.pair(c.warnings.map(x=>x.replaceAll("_"," ")).join(" · "),c.warnings.map(x=>I18N.code(x.replaceAll("_"," "))).join(" · ")));
  const edges=r.intersections.filter(edge=>slots.some(slot=>c.members[slot].includes(edge[slot])));
  const inside=edges.filter(edge=>edge.accepted && slots.every(slot=>c.members[slot].includes(edge[slot])));
  const summary=node(panel,"div"); summary.className="case-summary";
  node(summary,"strong",`${c.members.alkis.length} primary · ${c.members.osm.length} comparison`);
  if (c.relation === "one_to_one" && inside.length===1) {
    const pair=inside[0];
    const grid=node(summary,"div"); grid.className="case-metrics";
    for (const [label,value] of [["IoU",pct(pair.iou)],["Overlap",pair.intersection_m2.toFixed(1)+" m²"],
      ["Primary area",pair.alkis_m2.toFixed(1)+" m²"],["Comparison area",pair.osm_m2.toFixed(1)+" m²"]]) {
      const cell=node(grid,"div");node(cell,"small",label);node(cell,"b",value);
    }
  } else {
    node(summary,"p",I18N.pair(inside.length+" accepted pairs · no single-pair IoU",inside.length+" 个通过阈值的候选对 · 无单对 IoU"));
  }

  const overlap=details(panel,"Overlap & members");
  const pairText=(en,zh)=>I18N.pair(en,zh);
  const sourceName=slot=>{
    const v=r.metadata.sources?.[slot];
    return v? v.layer+" · "+String(v.fingerprint||"").slice(0,8):"";
  };
  const memberList=node(overlap,"div");memberList.className="review-members";
  for(const [slot,label,zh] of [["alkis","Primary","主图层"],["osm","Comparison","对比图层"]]){
    const g=node(memberList,"div");node(g,"strong",pairText(label+" · "+c.members[slot].length,zh+" · "+c.members[slot].length));
    node(g,"small",String(sourceName(slot)),true);
    for(const uid of c.members[slot]){const v=node(g,"code",compactKey(uid),true);v.title=uid;}
  }
  node(overlap,"small",pairText("All intersecting pairs touching this case; outside members and below-threshold intersections are included for context.","列出与本案例有关的所有相交对，包括组外及未达阈值的相交对，以供参考。"));
  if(edges.length){
    const sc=node(overlap,"div");sc.className="review-table-wrap";const t=node(sc,"table");t.className="review-pair-table";
    const head=node(node(t,"thead"),"tr");
    for(const h of [pairText("Pair / state","相交对／状态"),"IoU",pairText("Coverage P / C","覆盖率 主／对比"),pairText("Δ area C−P","面积差 对比−主")])node(head,"th",h);
    const body=node(t,"tbody");
    for(const e of [...edges].sort((a,b)=>Number(b.accepted)-Number(a.accepted))){
      const tr=node(body,"tr"), cell=node(tr,"td");
      for(const [slot,prefix] of [["alkis","P"],["osm","C"]]){
        const v=node(cell,"code",prefix+": "+compactKey(e[slot]),true);v.title=e[slot];
      }
      const accepted=node(cell,"b",e.accepted?pairText("Accepted","通过阈值"):pairText("Below threshold","未达阈值"));
      accepted.className=e.accepted?"tag done":"tag warn";
      node(tr,"td",pct(e.iou),true);
      node(tr,"td",pct(e.alkis_overlap_ratio)+" / "+pct(e.osm_overlap_ratio),true);
      node(tr,"td",(e.area_difference_m2>0?"+":"")+e.area_difference_m2.toFixed(1)+" m²",true);
    }
  }else node(overlap,"p",pairText("No recorded intersecting pairs.","无记录的相交对。"));
  dump(overlap,pairText("Exact intersection JSON","精确相交证据 JSON"),{members:c.members,intersections:edges});
  node(panel,"h3",stale?"Historical review":"Review · save under Deliver");
  const previous=p.reviews[selected];
  if (stale) {
    node(panel,"p",previous?.state||"Not reviewed");
    node(panel,"pre",previous?.note||"");
    if (historicalReviews.length) {
      dump(panel,"Historical reviews (previous snapshots · read-only)",historicalReviews);
    }
    return;
  }
  const state=input(panel,"Workflow status",previous?.state||"Not reviewed",["Not reviewed",...view.states]);
  const note=input(panel,"Research notes",previous?.note||"","textarea");
  note.rows=3;
  function record() {
    if (state.value==="Not reviewed") delete p.reviews[selected];
    else p.reviews[selected]={snapshot:s.sha256,case:selected,state:state.value,note:note.value};
    cases(false);persistDraft();
  }
  state.onchange=record;
  note.oninput=()=>{if(state.value==="Not reviewed") state.value="Needs investigation";record();};

  if (historicalReviews.length) {
    dump(panel,"Historical reviews (previous snapshots · read-only)",historicalReviews);
  }
}
function evidence() {
  const panel=$("side"), p=view.project, s=p.snapshot, r=s.result;
  panel.replaceChildren();
  panel.scrollTop=0;
  if (stale) node(panel,"h3","Historical · "+stale);
  if(stale==="Source changed" && screen==="import"){
    node(panel,"p",I18N.pair("Previous snapshot only. Review and export are disabled until both sources are opened and recomputed or rebound.","仅为上一份快照。打开两个图层并重新计算或绑定之前，无法继续复核或导出。"));
    const old=details(panel,I18N.pair("Previous snapshot evidence","上一快照证据"));
    renderSelectedReview(old,p,s,r);
    dump(old,I18N.pair("Snapshot binding","快照绑定"),{objective:s.objective,sha256:s.sha256,sources:r.metadata.sources});
    return;
  }
  renderSelectedReview(panel,p,s,r);
  renderCaseFacts(panel,p,s,r);
  if(selected) {
    const brief=details(panel,I18N.pair("Interpretation & limits","解释与限制"));brief.className="quality-brief";
    const aoi=r.summary.spatial_summary?.aoi;
    if(aoi) node(brief,"p",I18N.pair("Common study area (AOI): "+aoi.source_name,"共同研究区域（AOI）："+aoi.source_name));
    node(brief,"small","Threshold correspondence proportions are not entity match accuracy. No-candidate records are not proof of missing data.");
    node(brief,"small","Review does not establish scientific correctness.");
  }
  const analysis=details(panel,I18N.pair("Analysis guide","分析指南"));analysis.className="analysis-capabilities quality-brief";
  const dataStats=r.summary.spatial_summary;
  if(dataStats) node(analysis,"p",I18N.pair("Spatial structure · "+dataStats.pairs.threshold_candidates+" threshold candidate pairs; review overlap, area differences and 1:1 / 1:N / N:M relations.", "空间结构 · "+dataStats.pairs.threshold_candidates+" 个阈值候选对，可复核重叠、面积差及一对一／一对多／多对多关系。"));
  const mappings=r.summary.attribute_comparison?.mapping_count||0;
  node(analysis,"p",mappings?I18N.pair("Attribute readiness · "+mappings+" mapped field pair(s); check semantic declarations, missing values, units and tolerance. Only comparable evaluations enter disagreement rates.", "属性可比性 · 已配对 "+mappings+" 组字段，可检查语义、缺失值、单位和容差，仅可比评估进入差异率。"):
    I18N.pair("Attribute analysis not run · Pair comparable fields in Explore and declare their meanings / units before comparing.","尚未进行属性分析 · 在探索中配对字段并声明含义／单位后再比较。"));
  node(analysis,"p",I18N.pair("Next: filter review cues, record a decision, then export a source-bound project or GIS review layers.","下一步：筛选复核线索，记录判断，再导出与数据源绑定的项目或 GIS 复核图层。"));
  const sumDetails = details(panel,"Quality summary · "+(r.summary.spatial_summary
    ? r.summary.spatial_summary.components.total_with_candidates+" candidate components · "+r.summary.spatial_summary.cases.no_candidate_records+" no candidate"
    : r.summary.case_count+" cases"));
  sumDetails.open = !selected;
  renderQualitySummary(sumDetails, r.summary);
  renderPreflightPanel(panel, view.preflight);
  dump(panel,"Snapshot · "+s.sha256.slice(0,12),{objective:s.objective,sha256:s.sha256,sources:r.metadata.sources,
    configuration:r.metadata.configuration});


}
function renderCaseFacts(panel,p,s,r){
  if (!selected) return node(panel,"p","No review cases");
  const host=node(panel,"section");host.id="attributeFacts";host.tabIndex=-1;
  const caseFacts = r.facts.filter(x=>x.case_id===selected);
  if (!caseFacts.length) {
    node(host,"p","Geometry-only mode · 0 attribute evaluations. Open Explore to optionally pair fields.");
  }
  for (const f of caseFacts) {
    const row=r.metadata.configuration.mapping.mappings.find(x=>x.id===f.mapping_id);
    const card=node(host,"div"); card.className="fact";
    node(card,"strong",row.primary.field+" → "+row.comparison.field,true);
    const m=f.metrics, d=view.display[f.evidence_id];
    if (m) {
      const pair=node(card,"div");
      pair.className="readings";
      for (const role of roles) {
        const col=node(pair,"div");
        node(col,"small",role==="primary"?"Primary":"Comparison");
        node(col,"b",String(f.observations[role].raw)+" "+row.units[role],true);
      }
      node(card,"output",I18N.pair(d.signed+" "+m.unit+" · "+m.direction,d.signed+" "+m.unit+" · "+I18N.code(m.direction)));
      node(card,"p",I18N.pair(d.primary+" → "+d.comparison+" "+m.unit+" · absolute "+d.absolute+" "+m.unit,d.primary+" → "+d.comparison+" "+m.unit+" · 绝对差 "+d.absolute+" "+m.unit));
      node(card,"p",I18N.pair("Relative "+(m.relative_reason?"undefined · "+m.relative_reason:d.relative_percent+"%"),"相对差 "+(m.relative_reason?"未定义 · "+I18N.code(m.relative_reason):d.relative_percent+"%")));
      if ("within_absolute" in m) node(card,"b",(m.within_absolute?"Within":"Outside")+" ±"+d.absolute_limit+" "+m.unit);
      if ("within_relative" in m) node(card,"p",m.within_relative?"Within relative tolerance":"Outside relative tolerance");
      node(card,"small","Rounded · conditional on declared compatibility");
    }
    if ("literal_equal" in f) node(card,"h3",f.literal_equal?"Literal match":"Literal disagreement");
    if (f.reasons.length) node(card,"p",I18N.pair(f.reasons.join(" · ").replaceAll("_"," "),f.reasons.map(I18N.code).join(" · ")));
    if (f.observations) node(details(card,"Raw observations"),"pre",view.raw[f.evidence_id]);
    dump(card,"Exact facts & citation",f);
  }
}

function mergeSameSnapshotReviews(target, incoming, targetSha, validIds=null) {
  const conflicts = [];
  let added = 0;
  for (const [key, row] of Object.entries(incoming || {})) {
    if (!row || row.snapshot !== targetSha || row.case !== key) continue;
    if (validIds && !validIds.has(key)) continue;
    const existing = target[key];
    if (!existing) {
      target[key] = JSON.parse(JSON.stringify(row));
      added += 1;
      continue;
    }
    if (existing.state === row.state && existing.note === row.note) continue;
    const tag = "[Conflict · archived same-snapshot review (" + row.state + ")]: " + row.note;
    if (!existing.note.includes(tag)) {
      existing.note = existing.note ? existing.note + "\n\n" + tag : tag;
    }
    if (existing.state !== row.state) existing.state = "Needs investigation";
    conflicts.push(key);
  }
  return {added, conflicts};
}
function archiveSnapshotReviews(history, snapSha, objective, reviews) {
  if (!snapSha || !reviews || Object.keys(reviews).length === 0) return [];
  const existing = history.find(e => e.snapshot === snapSha);
  if (!existing) {
    history.push({snapshot: snapSha, objective, reviews: JSON.parse(JSON.stringify(reviews))});
    return [];
  }
  return mergeSameSnapshotReviews(existing.reviews, reviews, snapSha).conflicts;
}
function restoreHistoryForSnapshot(history, targetSha, targetReviews, validIds) {
  const remaining = [];
  let restored = 0;
  const conflicts = [];
  for (const entry of history) {
    if (entry.snapshot !== targetSha) {
      remaining.push(entry);
      continue;
    }
    const res = mergeSameSnapshotReviews(targetReviews, entry.reviews, targetSha, validIds);
    restored += res.added;
    conflicts.push(...res.conflicts);
  }
  return {remaining, restored, conflicts};
}
function accept(data, opts=false) {
  clearVersion(false);
  window.thresholdSensitivity?.reset();
  const restore = typeof opts === "boolean" ? opts : Boolean(opts.restore);
  const syncSettings = typeof opts === "boolean" ? opts : Boolean(opts.syncSettings);
  const nextSha = data.project?.snapshot?.sha256;
  const prevSha = prior?.snapshot?.sha256;
  const validIds = new Set((data.project?.snapshot?.result?.cases || []).map(c => c.id));
  const preservedSame = !restore && Boolean(nextSha && prevSha && nextSha === prevSha);
  let restoredFromHistory = 0;
  let reviewConflicts = [];
  if (restore) {
    historicalReviews = Array.isArray(data.project?.history)
      ? JSON.parse(JSON.stringify(data.project.history))
      : [];
    savedReviewsDigest = canonicalReviews(data.project?.reviews || {});
    savedHistoryDigest = JSON.stringify(historicalReviews);
  } else if (preservedSame) {
    data.project.reviews = prior.reviews;
    if (prior.selected && validIds.has(prior.selected)) {
      data.project.selected = prior.selected;
    }
    const pulled = restoreHistoryForSnapshot(historicalReviews, nextSha, data.project.reviews, validIds);
    historicalReviews = pulled.remaining;
    restoredFromHistory = pulled.restored;
    reviewConflicts = pulled.conflicts;
  } else {
    if (prior && prevSha && nextSha !== prevSha && Object.keys(prior.reviews || {}).length > 0) {
      archiveSnapshotReviews(historicalReviews, prevSha, prior.snapshot.objective, prior.reviews);
    }
    const pulled = restoreHistoryForSnapshot(historicalReviews, nextSha, data.project.reviews, validIds);
    historicalReviews = pulled.remaining;
    restoredFromHistory = pulled.restored;
    reviewConflicts = pulled.conflicts;
    if (restoredFromHistory > 0 || reviewConflicts.length > 0) {
      const firstReviewed = Object.keys(data.project.reviews)[0];
      if (firstReviewed && validIds.has(firstReviewed)) data.project.selected = firstReviewed;
      savedReviewsDigest = "[]";
    } else {
      savedReviewsDigest = canonicalReviews(data.project?.reviews || {});
    }
  }
  prior=data.project;
  view=data;
  stale=data.status==="current"?"":data.status;
  const p=data.project;
  selected=p?.selected;
  if (restore || syncSettings) {
    autoDemoObjective=false;
    $("objective").value=p.snapshot.objective;
    if (!stale) settings(p.snapshot.result.metadata.configuration);
  }
  page("compare");
  document.querySelectorAll("#rows > details").forEach((d,i)=>d.open=p.snapshot.result.metadata.configuration.mapping.mappings[i]?.confirmation==="pending");
  $("settings").parentElement.scrollTop=0;
  $("find").value="";
  $("filterRelation").value="all";
  $("filterReview").value="all";
  $("queueOrder").value="source";
  if (selected) {
    const idx = p.snapshot.result.cases.findIndex(c => c.id === selected);
    listOffset = idx >= 0 ? Math.floor(idx / PAGE_SIZE) * PAGE_SIZE : 0;
  } else {
    listOffset = 0;
  }
  cases(false); evidence(); if(!stale)setMapFocus(true);draw();updateDraftBanner();
  const sum=p.snapshot.result.summary, sp=sum.spatial_summary;
  const geomText = sp
    ? sp.pairs.threshold_candidates+" candidate pairs · "+sp.components.total_with_candidates+" candidate groups · "+sp.cases.no_candidate_records+" no-candidate records"
    : sum.case_count+" cases";
  const attrText = sum.attribute_comparison?.mapping_count===0
    ? "geometry-only (0 attribute evaluations)"
    : sum.overall.comparable+" comparable / "+sum.overall.evaluations+" evaluations";
  const revNote = reviewConflicts.length
    ? " · " + reviewConflicts.length + " same-snapshot review conflict(s) merged (" + reviewConflicts.join(", ") + ")"
    : restoredFromHistory > 0
      ? " · " + restoredFromHistory + " archived review(s) restored for this snapshot"
      : preservedSame && Object.keys(p.reviews).length
        ? " · " + Object.keys(p.reviews).length + " review(s) preserved"
        : "";
  const geomZh=sp?`${sp.pairs.threshold_candidates} 个候选对 · ${sp.components.total_with_candidates} 个候选分组 · ${sp.cases.no_candidate_records} 个无候选`:`${sum.case_count} 个案例`;
  const attrZh=sum.attribute_comparison?.mapping_count===0?"仅几何（0 次属性评估）":`${sum.overall.comparable} / ${sum.overall.evaluations} 项可比`;
  const revZh=reviewConflicts.length?` · 已合并 ${reviewConflicts.length} 个同快照复核冲突（${reviewConflicts.join(", ")}）`:restoredFromHistory>0?` · 已恢复 ${restoredFromHistory} 项历史复核`:preservedSame&&Object.keys(p.reviews).length?` · 已保留 ${Object.keys(p.reviews).length} 项复核`:"";
  message(stale?"Historical only · "+stale+" · Import both original layers and rebind":
    I18N.pair(geomText+" · "+attrText+revNote+" · save project under Deliver",geomZh+" · "+attrZh+revZh+" · 请在交付页保存项目"),!!stale || reviewConflicts.length > 0);
}
async function explore(reset) {
  checkSourcePair();
  if (!reset && view?.project && !stale) {
    page("explore"); profiles(); message("Profiles current · return to Compare for reviews"); return;
  }
  window.thresholdSensitivity?.reset();
  const data=await api("explore",reset?{rows:[],rule:defaults,
    scopes:{primary:{mode:"all"},comparison:{mode:"all"}}}:request());
  view=data; stale=""; selected=null;
  if (reset) settings();
  page("explore"); profiles(); draw();
  const profileStatus=roles.map(r=>{
    const sample=view.explore.profiles[r][0];
    const total=d=>Object.values(d.counts).reduce((a,b)=>a+b,0);
    const counts=sample?[sample.observed.imported,sample.observed.eligible,sample.scoped].map(total).join(" / "):null;
    return [r,counts];
  });
  message(I18N.pair(profileStatus.map(([r,c])=>r+" · "+(c??"no fields")).join("     |     ")+"    · imported / eligible / in scope",profileStatus.map(([r,c])=>I18N.code(r)+" · "+(c??"无字段")).join("     |     ")+"    · 已导入 / 合格 / 范围内"));
}
function updateExportCount() {
  if (!view?.project) return;
  const scope = $("exportScope").value;
  const list = scope === "filtered" ? filteredCases() : view.project.snapshot.result.cases;
  const pCount = list.reduce((n, c) => n + c.members.alkis.length, 0);
  const cCount = list.reduce((n, c) => n + c.members.osm.length, 0);
  I18N.set($("bundleScope"),I18N.pair("GIS scope: "+list.length+" cases · "+pCount+" primary / "+cCount+" comparison","GIS 范围："+list.length+" 个案例 · "+pCount+" 主图层 / "+cCount+" 对比图层"));
  I18N.set($("exportCount"),"Scope: " + (scope === "filtered" ? "Current filtered cases" : "All cases") +
    " · " + list.length + " cases (" + pCount + " primary · " + cCount + " comparison features)");
}
async function download(kind) {
  if (stale) throw Error("Recompute before export");
  const p=view.project;
  const payload = {kind,snapshot:p.snapshot.sha256,reviews:p.reviews,selected};
  if (historicalReviews.length) payload.history = historicalReviews;
  if (["gpkg","csv_features","csv_pairs","bundle"].includes(kind)) {
    const scope = $("exportScope").value;
    payload.export_scope = scope;
    if (scope === "filtered") payload.case_ids = filteredCases().map(c => c.id);
  }
  const result=await api("deliver",payload);
  const link=document.createElement("a");
  const filenames = {
    bundle: "polygon-review-evidence-" + (payload.export_scope || "all") + ".zip",
    project: "generic-project.json",
    evidence: "generic-evidence.json",
    markdown: "generic-markdown.md",
    gpkg: "review-layers-" + (payload.export_scope || "all") + ".gpkg",
    csv_features: "review-features-" + (payload.export_scope || "all") + ".csv",
    csv_pairs: "candidate-pairs-" + (payload.export_scope || "all") + ".csv",
  };
  link.download = filenames[kind] || ("generic-" + kind + ".json");
  let blob;
  if (result.encoding === "base64") {
    const bin = atob(result.data);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    blob = new Blob([bytes], {type: result.mime});
  } else {
    blob = new Blob([result.text], {type: result.mime + ";charset=utf-8"});
  }
  link.href=URL.createObjectURL(blob);
  link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  if (kind==="project" || kind==="bundle") {savedReviewsDigest=canonicalReviews(p.reviews);savedHistoryDigest=JSON.stringify(historicalReviews);clearSavedDraft();}
  const c = result.counts;
  message(c
    ? "Local " + kind + " downloaded · " + c.export_scope + " (" + c.cases + " cases · " +
      c.primary_features + " primary · " + c.comparison_features + " comparison · " +
      c.threshold_candidate_pairs + "/" + c.intersecting_pairs + " threshold/intersecting pairs" +
      (c.excluded_cross_scope_pairs ? " · " + c.excluded_cross_scope_pairs + " cross-scope edge(s) excluded" : "") + ")"
    : "Local "+kind+" downloaded · full evidence");
}
$("import").onclick=()=>page("import");
$("checkSpatial").onclick=async()=>{
  try { checkSourcePair(); } catch(e) { return message(e.message,true); }
  const objective = $("objective").value.trim() || DEFAULT_GEOM_OBJECTIVE;
  const cfg = prior?.snapshot?.result?.metadata?.configuration;
  const sameRule = Boolean(cfg && Object.keys(defaults).every(k => cfg.rule?.[k] === defaults[k]));
  const sameScopes = Boolean(cfg && roles.every(r => cfg.scopes?.[r]?.mode === "all"));
  const sameGeomDefaults = Boolean(!stale && cfg && !cfg.aoi && cfg.mapping.mappings.length===0 &&
    sameRule && sameScopes && prior.snapshot.objective===objective);
  if (!sameGeomDefaults && (await promptUnsaved("Running geometry-first correspondence with changed settings or sources will create a new snapshot.")) === "cancel") {
    return;
  }
  run(async()=>{
    $("objective").value = objective;
    const data = await api("compare", {objective, rows:[], rule:defaults,
      scopes:{primary:{mode:"all"},comparison:{mode:"all"}}});
    accept(data, {restore: false, syncSettings: true});
  });
};
$("inspect").onclick=async()=>{
  if ((await promptUnsaved("Exploring fields from scratch will clear the active comparison view.")) === "cancel") return;
  run(()=>explore(true));
};
$("refresh").onclick=async()=>{
  if (stale && (await promptUnsaved("Refreshing profiles with modified settings will leave the active comparison view.")) === "cancel") return;
  run(()=>explore(false));
};
$("explore").onclick=()=>{
  if (!view?.explore || stale==="Source changed") return $("inspect").click();
  page("explore"); profiles();
  message("Profiles reflect the last computation. Refresh after changing scope or parsing.");
};
$("settings").oninput=e=>{
  if (e.target === $("objective")) autoDemoObjective=false;
  if (e.target === $("aoiFile") || e.target === $("aoiCrs") || e.target === $("aoiMode")) return;
  invalidate("Configuration changed");
};
$("aoiMode").onchange=()=>{
  if ($("aoiMode").value === "all_sources" && activeAoi) {
    activeAoi = null;
    invalidate("AOI cleared");
  }
  syncAoiUi();
};
$("aoiFile").onchange=()=>run(async()=>{
  if (!$("aoiFile").files.length) return;
  const f = $("aoiFile").files[0];
  const text = await f.text();
  $("aoiFile").value = "";syncFileChooser($("aoiFile"));
  const res = await api("aoi_upload", {name: f.name, text, crs: $("aoiCrs").value.trim()});
  activeAoi = res.aoi;
  syncAoiUi();
  invalidate("AOI changed");
  message("AOI validated (" + activeAoi.crs + ") · click Compare candidates to apply");
});
$("aoiDrawBtn").onclick=()=>{
  if (!map || !view?.map?.bounds) return message("Run a comparison or explore layers before drawing on the map", true);
  message("Drag a rectangle on the map to define the common study area (AOI)");
  map.setBoxDraw(bounds => run(async()=>{
    const res = await api("aoi_bbox", {bounds});
    activeAoi = res.aoi;
    syncAoiUi();
    invalidate("AOI changed");
    message("Map AOI rectangle validated (OGC:CRS84) · click Compare candidates to apply");
  }));
};
$("aoiClearBtn").onclick=()=>{
  activeAoi = null;
  $("aoiMode").value = "all_sources";
  syncAoiUi();
  invalidate("AOI cleared");
  message("AOI cleared · click Compare candidates to restore All sources");
};
$("add").onclick=()=>{pair();invalidate("New mapping");};
$("run").onclick=async()=>{
  if (stale && (await promptUnsaved("Recomputing with modified settings will create a new snapshot; prior reviews will not transfer.")) === "cancel") {
    return;
  }
  run(async()=>{checkSourcePair();accept(await api("compare",request()));});
};
const versionLabels={new:["New records","新增记录"],changed:["Changed evidence","证据变化"],unchanged:["Unchanged evidence","证据不变"],incomparable:["Not comparable","不可比"],disappeared:["Previous-only disappeared","仅旧版本消失记录"],review:["Review changes","复核变化"]};
const versionReasons={geometry:["Geometry differs","几何不同"],mapped_attributes:["Mapped observation differs","所配属性不同"],candidate_evidence:["Candidate evidence differs","候选证据不同"],attribute_evidence:["Attribute evidence differs","属性证据不同"],same_review_evidence:["Same compared evidence","比较证据相同"],membership_changed:["Membership changed (split/merge or changed candidate group)","成员变化（拆分、合并或候选组不同）"],entered_scope:["Entered scope","进入范围"],left_scope:["Left scope","离开范围"],stable_ids_not_in_previous_source:["IDs absent from previous source","旧源中无该 ID"],stable_ids_not_in_current_source:["IDs absent from current source","当前源中无该 ID"]};
function clearVersion(redraw=true){
  versionReport=null;versionIndex=new Map();document.querySelector("main").classList.remove("version-active");
  $("versionResults").hidden=true;$("versionChips").replaceChildren();$("versionOldList").replaceChildren();
  for(const opt of $("filterRelation").options)if(opt.value.startsWith("version_")){opt.hidden=true;opt.disabled=true;}
  if($("filterRelation").value.startsWith("version_"))$("filterRelation").value="all";
  if(redraw&&view?.project){cases(true);evidence();}
}
function chooseVersionFilter(kind){
  $("filterRelation").value="version_"+kind;$("filterReview").value="all";$("find").value="";$("queueOrder").value="cues";
  for(const chip of $("versionChips").querySelectorAll("button"))chip.setAttribute("aria-pressed",String(chip.dataset.version===kind));
  cases(true);
  const target=filteredCases().find(isUnresolved)||filteredCases()[0];if(target)choose(target.id,{pan:true});
}
function versionKeys(members){return members.slice(0,6).map(([role,key])=>(role==="alkis"?"P: ":"C: ")+String(JSON.parse(key)[1])).join(" · ")+(members.length>6?" …":"");}
function showVersion(report){
  versionReport=report;document.querySelector("main").classList.add("version-active");versionIndex=new Map(report.rows.filter(r=>r.current_case!==null).map(r=>[r.current_case,r]));
  $("versionResults").hidden=false;$("versionDetails").open=false;
  const counts=report.current_counts,review=counts.new+counts.changed+counts.incomparable;
  const labels=[["review",review],...["new","changed","incomparable","unchanged"].map(k=>[k,counts[k]])];
  for(const [key,n] of labels){
    const o=[...$("filterRelation").options].find(o=>o.value==="version_"+key);o.hidden=false;o.disabled=false;
    const b=node($("versionChips"),"button",I18N.pair(versionLabels[key][0]+" · "+n,versionLabels[key][1]+" · "+n));b.type="button";b.dataset.version=key;b.disabled=n===0;b.onclick=()=>chooseVersionFilter(key);
  }
  const old=report.previous_only_counts;
  I18N.set($("versionSummary"),I18N.pair("Previous-only: "+old.disappeared+" absent IDs · "+old.incomparable+" not comparable. Unchanged ≠ reviewed. "+(report.source_versions_changed?"Source bytes changed.":"Same source bytes."),
    "仅旧版本："+old.disappeared+" 记录 ID 消失 · "+old.incomparable+" 不可比。证据不变 ≠ 已复核。"+(report.source_versions_changed?"源文件字节变化。":"源文件字节相同。")));
  for(const row of report.rows.filter(r=>r.current_case===null).slice(0,20)){
    const line=node($("versionOldList"),"div");node(line,"strong",I18N.pair(versionLabels[row.status][0],"旧记录 · "+versionLabels[row.status][1]));
    node(line,"small",row.previous_cases.join(" · "),true);node(line,"small",versionKeys(Object.values(row.previous_members).flat()),true);
    for(const rev of row.previous_reviews)node(line,"p",rev.note||rev.state,true);
  }
  if(old.disappeared+old.incomparable>20)node($("versionOldList"),"small",I18N.pair("First 20 shown. Full list in version evidence JSON.","仅显示前 20 项；完整列表见版本证据 JSON。"));
  chooseVersionFilter(review?"review":"unchanged");
}
async function raw64(file){
  if(!file||file.size>16*1024*1024)throw Error("Choose each exact previous GeoJSON under 16 MiB");
  const a=new Uint8Array(await file.arrayBuffer());let binary="";
  for(let i=0;i<a.length;i+=32768)binary+=String.fromCharCode(...a.subarray(i,i+32768));
  return btoa(binary);
}
$("versionRun").onclick=()=>run(async()=>{
  clearVersion();
  const p=$("versionProject").files[0],a=$("versionPrimary").files[0],b=$("versionComparison").files[0],expected=$("versionReopen").files[0];
  if(!p||!a||!b||!$("versionDeclare").checked)throw Error("Choose previous project, both exact GeoJSON files and confirm stable IDs/coverage");
  if(stale||!view?.project)throw Error("Current comparison required");
  if(p.size+a.size*1.35+b.size*1.35+(expected?.size||0)>24*1024*1024)throw Error("Version comparison request exceeds local size limit; use a smaller region");
  const data={snapshot:view.project.snapshot.sha256,previous_project:await p.text(),previous_sources:{alkis:await raw64(a),osm:await raw64(b)},stable_id_fields:{primary:$("versionPrimaryId").value.trim(),comparison:$("versionComparisonId").value.trim()},same_coverage:$("versionDeclare").checked,expected_report:expected?await expected.text():null};
  const r=await api("version_review",data);showVersion(r.report);
  I18N.set($("versionHint"),I18N.pair("Exact previous inputs rechecked. No reviews moved.","已重新核验旧输入；未迁移复核记录。"));message(I18N.pair("Version evidence compared locally","已在本地比较版本证据"));
});
$("versionClear").onclick=()=>clearVersion();
$("versionDownload").onclick=()=>{
  if(!versionReport||stale||versionReport.current_snapshot_sha256!==view?.project?.snapshot.sha256)return;
  const u=URL.createObjectURL(new Blob([JSON.stringify(versionReport,null,2)],{type:"application/json"})),a=document.createElement("a");
  a.href=u;a.download="polygon-version-review-"+versionReport.current_snapshot_sha256.slice(0,12)+".json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
};
for(const id of ["versionProject","versionPrimary","versionComparison","versionPrimaryId","versionComparisonId","versionDeclare","versionReopen"])$(id).addEventListener("change",()=>{clearVersion();I18N.set($("versionHint"),"");});

$("compare").onclick=()=>{
  if (!view?.project) return message("Check spatial correspondence or explore fields first",true);
  page("compare");evidence();
};
$("deliver").onclick=()=>{
  if (!view?.project || stale) return message("Current comparison required · rebind or recompute",true);
  page("deliver"); evidence();
  $("delivery").parentElement.scrollTop=0;
  updateExportCount();
  const s=view.project.snapshot.result.summary;
  $("totals").replaceChildren();
  renderQualitySummary($("totals"), s);
  dump($("totals"),"Population & exclusions (raw JSON)",s);
};
$("exportScope").onchange=updateExportCount;
for (const kind of ["project","markdown","evidence"])
  $(kind==="project"?"save":kind).onclick=()=>run(()=>download(kind));
$("exportBundle").onclick=()=>run(()=>download("bundle"));
$("exportGpkg").onclick=()=>run(()=>download("gpkg"));
$("exportCsvFeatures").onclick=()=>run(()=>download("csv_features"));
$("exportCsvPairs").onclick=()=>run(()=>download("csv_pairs"));
$("project").onchange=async()=>{
  if (!$("project").files.length) return;
  if ((await promptUnsaved("Opening another project will replace the active workspace.")) === "cancel") {
    $("project").value="";syncFileChooser($("project"));
    return;
  }
  run(async()=>{
    const text=await $("project").files[0].text();
    $("project").value="";syncFileChooser($("project"));
    const result=await api("reopen",{text});
    savedText=text;accept(result,true);
  });
};
$("rebind").onclick=()=>run(async()=>accept(await api("reopen",{text:savedText}),true));
$("find").oninput=()=>cases(true);
$("filterRelation").onchange=()=>{if($("filterRelation").value==="anomalies"||$("filterRelation").value.startsWith("triage_"))$("queueOrder").value="cues";cases(true);};
$("queueOrder").onchange=()=>cases(true);
$("prevUnresolved").onclick=()=>moveUnresolved(-1);
$("nextUnresolved").onclick=()=>moveUnresolved(1);
$("filterReview").onchange=()=>cases(true);
$("prevPage").onclick=()=>{ listOffset = Math.max(0, listOffset - PAGE_SIZE); cases(false); };
$("nextPage").onclick=()=>{ listOffset += PAGE_SIZE; cases(false); };
$("clearAndLocate").onclick=()=>{
  $("filterRelation").value="all";
  $("filterReview").value="all";
  $("find").value="";
  $("queueOrder").value="source";
  listOffset = 0;
  cases(false);
  if (selected) choose(selected);
};
for (const s of slots) $(s).onchange=()=>{renderMapReviewLegend();map?.drawSoon();};
$("reviewOverlay").onchange=()=>{renderMapReviewLegend();map?.drawSoon();};
$("referenceVisible").onchange=()=>{referenceStatus();if(!$("referenceVisible").checked)delete $("canvas").dataset.referenceFeatures;map?.drawSoon();};
$("referenceClear").onclick=()=>{clearReference();delete $("canvas").dataset.referenceFeatures;};
$("referenceFile").onchange=async()=>{
  const file=$("referenceFile").files[0];if(!file||!view?.map?.bounds)return;
  try{
    if(file.size>8*1024*1024)throw Error("Reference file exceeds 8 MiB");
    const geojson=JSON.parse(await file.text());
    const {reference:r}=await api("context",{geojson});
    if(r.analysis_crs!==view?.map?.analysis_crs)throw Error("Map projection changed; select reference again");
    localReference=r;$("referenceVisible").disabled=false;$("referenceVisible").checked=true;$("referenceClear").disabled=false;
    referenceStatus();map.drawSoon();
  } catch(e){clearReference();message(e.message,true);}
};
$("focusMap").onclick=()=>{setMapFocus($("focusMap").getAttribute("aria-pressed")!=="true");if(view?.map?.bounds&&!selected)map.fit(view.map.bounds,40);};
$("fit").onclick=()=>map.fit(view.map.bounds,40);
$("fitFiltered").onclick=()=>{if(!stale&&!window.thresholdSensitivity?.active()){const bounds=mapMembersBounds(filteredCases());if(bounds)map.fit(bounds,40);}};
$("plus").onclick=()=>map.zoom(1.5);
$("minus").onclick=()=>map.zoom(1/1.5);
$("locate").onclick=()=>locateCase(true);
// Preserve the full extent when moving between desktop and stacked layouts.
window.addEventListener("resize",()=>{
  if (view?.map?.bounds && map) map.fit(view.map.bounds,40);
});
$("startImport").onclick=()=>{
  const file=$("uploads").querySelector("input[type=file]");if(file){file.focus();file.click();}
};
$("guideAttributes").onclick=()=>{
  const detail=$("preflightPanel");if(!stale && detail){detail.open=true;detail.scrollIntoView({block:"start"});detail.querySelector("summary")?.focus();}
};
$("guideDeliver").onclick=()=>$("deliver").click();
$("demo").onclick=()=>run(async()=>{
  const data=await api("demo");
  slots.forEach((s,i)=>{
    loaded.add(s);demoSlots.add(s);
    I18N.set($("uploads").children[i].querySelector("p"),"Synthetic · canopy"+i+".geojson");
  });
  accept(data,true);autoDemoObjective=true;
  message("Forest example · synthetic data · select a plot to inspect its evidence");
});
slots.forEach(importBox);
enhanceFileChooser($("project"),"Open project","Choose saved project file");
enhanceFileChooser($("aoiFile"),"Choose file…","Choose AOI file");
enhanceFileChooser($("referenceFile"),"Choose file…","Choose local reference file");
enhanceFileChooser($("thresholdReopen"),"Choose file…","Choose sensitivity evidence file");
page("import");
$("draftRestore").onclick=()=>run(async()=>{
  const p=view?.project, sha=p?.snapshot?.sha256, d=readDrafts()[sha];
  if(!d||stale)throw Error("Draft requires the exact current snapshot");
  restoringDraft=true;
  const oldSaved=savedReviewsDigest, oldHistory=savedHistoryDigest;
  try{
    const saved=await api("deliver",{kind:"project",snapshot:sha,reviews:d.reviews,selected:d.selected,history:d.history||[]});
    const result=await api("reopen",{text:saved.text});
    if(result.status!=="current")throw Error("Draft source mismatch");
    accept(result,true);ownedDrafts.add(sha);savedReviewsDigest=oldSaved;savedHistoryDigest=oldHistory;
    message(I18N.pair("Matching draft restored · download project to retain it.","已恢复对应草稿 · 请下载项目保留记录。"));
  }finally{restoringDraft=false;persistDraft();updateDraftBanner();}
});
const projectOwnerReady=run(async()=>{owner=(await api("start")).owner;message("Choose two local polygon sources or open a saved project");updateDraftBanner();});
window.projectLinkedImport=async(files)=>{
  await projectOwnerReady;
  if(!owner||files.length!==2)throw Error("Project import unavailable");
  for(const [i,f] of files.entries()){
    const box=$("uploads").children[i],input=box.querySelector('input[type="file"]');
    const transfer=new DataTransfer();transfer.items.add(f);input.files=transfer.files;syncFileChooser(input);
    await input.onchange();
    const open=box.querySelector("button");
    if(!open||!box.querySelector("select")||box.querySelector("select").value!=="Features")throw Error("Project GeoJSON layer unavailable");
    await open.onclick();
    if(!loaded.has(slots[i]))throw Error("Project layer did not open");
  }
};
window.projectLinkedReference=async(refs)=>{
  if(document.body.inert||stale||!view?.project||loaded.size!==2)throw Error("Run a current comparison first");
  return await api("project_reference",{snapshot:view.project.snapshot.sha256,sources:refs});
};

window.projectLinkedState=()=>stale?"stale":view?.project?"complete":"ready";
