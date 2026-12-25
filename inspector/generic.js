"use strict";
const $ = id => document.getElementById(id);
const roles = ["primary","comparison"], slots = ["alkis","osm"];
const defaults = {min_area_m2:4, iou:0.5, larger_fraction:0.65, smaller_fraction:0.1};
const terms = ["definition","statistical_object","aggregation","temporal_basis","conditions","uncertainty"];
let prior;
let owner, view, map, selected, savedText, stale = "", screen, serial = 0, listOffset = 0;
let savedReviewsDigest = "{}", historicalReviews = [], activeAoi = null;
let triageFocus = false;
const panelOpen = {summary: null, preflight: null};
const PAGE_SIZE = 200;
const loaded = new Set(), rows = [], scopes = {};
const DEFAULT_GEOM_OBJECTIVE = "Geometry-first spatial correspondence check";
function pct(value) {
  return value === null || value === undefined ? "N/A" : (value * 100).toFixed(1) + "%";
}
function canonicalReviews(reviews) {
  const entries = Object.entries(reviews || {}).sort(([a], [b]) => a.localeCompare(b));
  return JSON.stringify(entries);
}
function hasUnsavedReviews() {
  const rev = view?.project?.reviews;
  return Boolean(rev && Object.keys(rev).length > 0 && canonicalReviews(rev) !== savedReviewsDigest);
}
function promptUnsaved(reasonText) {
  if (!hasUnsavedReviews()) return Promise.resolve("proceed");
  const dlg = $("unsavedDialog");
  const count = Object.keys(view.project.reviews).length;
  $("unsavedMessage").textContent = "You have " + count + " unsaved review" + (count > 1 ? "s" : "") + ". " + reasonText;
  const canSave = Boolean(view?.project && !stale);
  $("unsavedSave").hidden = !canSave;
  $("unsavedHint").hidden = canSave;
  $("unsavedHint").textContent = canSave ? "" : "Current snapshot is historical/stale and cannot be exported. Cancel to keep reviewing or continue to archive prior reviews as read-only history.";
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
function syncAoiPlacement() {
  const panel = $("aoiPanel");
  if (!panel) return;
  if (screen === "import") {
    $("aoiSlotImport").append(panel);
    panel.hidden = loaded.size < 2 && !activeAoi;
  } else {
    $("aoiSlotSettings").append(panel);
    panel.hidden = false;
  }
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
  syncAoiPlacement();
  if (name==="import" && !view?.project) {
    $("side").replaceChildren();
    node($("side"),"h2","Research evidence");
    node($("side"),"p","Select two layers (and optional AOI), then check spatial correspondence or explore fields. No mapping is confirmed automatically.");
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
  file.onchange = async () => {
    if (!file.files.length) return;
    if ((await promptUnsaved("Replacing a source layer will start a new snapshot; prior reviews will stay historical only.")) === "cancel") {
      file.value = "";
      return;
    }
    run(async()=>{
      invalidate("Source changed");
      loaded.delete(slot);
      config.replaceChildren();
      status.replaceChildren();
      $("demoWrap")?.remove();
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
        syncAoiPlacement();
        message(loaded.size===2?"Ready to configure optional AOI and check spatial correspondence, explore fields, or rebind a project":"Open the second layer");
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
  $("aoiStatus").textContent = activeAoi
    ? activeAoi.source_name + " (" + activeAoi.mode + ") · " + activeAoi.crs + " (" + activeAoi.crs_units + ") · " +
      activeAoi.sha256.slice(0, 12) + " · positive-area full geometry"
    : "No AOI loaded · All sources active";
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
      node(box, "p", label + ": " + ly.imported + " imported · " + ly.valid_geometry + " valid · " +
        ly.in_scope + " in scope" + (ly.excluded_total ? " (" + ly.excluded_total + " excluded: " + excl + ")" : "") +
        aoiExtra + " · " + ly.in_candidate_components + " in threshold candidates (" + pct(ly.threshold_correspondence_rate) + ") · " +
        ly.in_one_to_one + " in 1:1 (" + pct(ly.one_to_one_rate) + ") · " + ly.no_candidate + " no candidate");
    }
    if (sp.aoi) {
      node(box, "p", "Common study area (AOI): " + sp.aoi.source_name + " (" + sp.aoi.mode + ") · " +
        sp.aoi.crs + " (" + sp.aoi.crs_units + ") · " + sp.aoi.area_m2 + " m² · " +
        (sp.components.crosses_aoi_boundary || 0) + " boundary-crossing case(s) · full geometries preserved.");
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
  return view?.project ? view.project.snapshot.result.cases.filter(matchesFilter) : [];
}
function syncListNotice(filtered) {
  if (!selected) {
    $("listNotice").hidden = true;
    return;
  }
  const inFiltered = filtered.some(c => c.id === selected);
  $("listNotice").hidden = inFiltered;
  if (!inFiltered) {
    $("listNoticeText").textContent = "Selected case " + selected + " is excluded by the current filter.";
  }
}
function choose(id, {pan=false}={}) {
  triageFocus = true;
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
    if (foundBtn && !pan) foundBtn.scrollIntoView({block:"nearest",inline:"nearest"});
  }
  if (pan) locateCase(false);
}
function matchesFilter(c) {
  const rel = $("filterRelation").value;
  if (rel === "anomalies") {
    if (c.relation === "one_to_one" && !c.warnings.includes("weak_overlap") && !c.warnings.includes("competing_below_threshold")) return false;
  } else if (rel === "candidates") {
    if (c.relation === "no_candidate") return false;
  } else if (rel === "weak_overlap" || rel === "competing_below_threshold" || rel === "crosses_aoi_boundary") {
    if (!c.warnings.includes(rel)) return false;
  } else if (rel !== "all" && c.relation !== rel) {
    return false;
  }
  const rev = $("filterReview").value;
  const state = view.project.reviews[c.id]?.state || "";
  if (rev === "unreviewed" && state) return false;
  if (rev === "reviewed" && !state) return false;
  if (!["all","unreviewed","reviewed"].includes(rev) && state !== rev) return false;
  const q = $("find").value.trim().toLowerCase();
  if (q) {
    const hay = (c.id + " " + c.relation + " " + c.warnings.join(" ") + " " + state + " " +
      c.members.alkis.join(" ") + " " + c.members.osm.join(" ")).toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}
function cases(resetPage=false) {
  if (resetPage) listOffset = 0;
  const all=view.project.snapshot.result.cases;
  const filtered=all.filter(matchesFilter);
  const maxOffset = Math.floor(Math.max(0, filtered.length - 1) / PAGE_SIZE) * PAGE_SIZE;
  listOffset = Math.max(0, Math.min(listOffset, maxOffset));
  const sp=view.project.snapshot.result.summary.spatial_summary;
  $("count").textContent = filtered.length===all.length
    ? (sp ? all.length+" cases ("+sp.components.total_with_candidates+" candidates · "+sp.cases.no_candidate_records+" no candidate)" : all.length+" cases")
    : filtered.length+" of "+all.length+" cases";
  const visible = filtered.slice(listOffset, listOffset + PAGE_SIZE);
  const paginated = filtered.length > PAGE_SIZE;
  $("pager").hidden = !paginated;
  if (paginated) {
    const start = listOffset + 1, end = listOffset + visible.length;
    $("pageInfo").textContent = start + "–" + end + " of " + filtered.length;
    $("prevPage").disabled = listOffset === 0;
    $("nextPage").disabled = end >= filtered.length;
  }
  $("list").replaceChildren();
  for (const c of visible) {
    const b=node($("list"),"button");
    b.dataset.id=c.id;
    b.setAttribute("aria-current",selected===c.id);
    b.append(document.createTextNode(c.id+" · "+c.relation.replaceAll("_"," ")));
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
  const defaultOpen = !stale && !triageFocus && (pf.readiness.length > 0 || view.project.snapshot.result.facts.length === 0);
  wrap.open = panelOpen.preflight !== null ? panelOpen.preflight : defaultOpen;
  wrap.firstElementChild.addEventListener("click", () => { panelOpen.preflight = !wrap.open; });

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
      const head = node(card, "strong", r.primary_field + " ↔ " + r.comparison_field + " ");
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
      node(card, "strong", s.primary_field + " ↔ " + s.comparison_field);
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

  // 3. Compact, scannable AOI-aware field cards (no mid-word wrapping; full details expandable)
  const counterparts = {primary: {}, comparison: {}};
  for (const r of pf.readiness) {
    (counterparts.primary[r.primary_field] ||= []).push(r.comparison_field + " (" + r.status_label + ")");
    (counterparts.comparison[r.comparison_field] ||= []).push(r.primary_field + " (" + r.status_label + ")");
  }
  for (const s of pf.suggestions) {
    (counterparts.primary[s.primary_field] ||= []).push("suggested ↔ " + s.comparison_field);
    (counterparts.comparison[s.comparison_field] ||= []).push("suggested ↔ " + s.primary_field);
  }
  for (const [role, label] of [["primary", "Primary"], ["comparison", "Comparison"]]) {
    const inv = details(box, label + " fields (" + pf.fields[role].length + " · AOI/scope aware)");
    for (const f of pf.fields[role]) {
      const card = node(inv, "details");
      card.className = "field-card";
      const sum = node(card, "summary");
      const left = node(sum, "span", f.field);
      const badge = node(left, "span", f.unpaired_reason ? "No counterpart" : "Has pair/hint");
      badge.className = "tag " + (f.unpaired_reason ? "err" : "done");
      const meta = node(sum, "span");
      meta.className = "field-meta";
      const d = f.denominators;
      const tSpan = node(meta, "span", f.inferred_types[0] || "unknown");
      tSpan.className = "field-type";
      node(meta, "span", "· " + pct(d.in_scope.non_null_rate) + " valid");

      const body = node(card, "div");
      body.className = "field-card-body";
      const cpList = counterparts[role][f.field];
      node(body, "p", "Counterpart: " + (cpList ? cpList.join(", ") : "No corresponding field in other layer"));
      node(body, "p", "Types: " + f.inferred_types.join(", ") +
        (f.source_type ? " (source: " + f.source_type + ")" : "") +
        " · Unit hints: " + (f.unit_hints.length ? f.unit_hints.join(", ") : "none"));
      node(body, "p", "Denominators (valid / total): Full " + d.full_layer.present + "/" + d.full_layer.total +
        " (" + pct(d.full_layer.non_null_rate) + ") · Scope " + d.in_scope.present + "/" + d.in_scope.total +
        " (" + pct(d.in_scope.non_null_rate) + ") · 1:1 " + d.one_to_one_candidates.present + "/" + d.one_to_one_candidates.total +
        " (" + pct(d.one_to_one_candidates.non_null_rate) + ")");
      node(body, "p", "In scope missing: " + d.in_scope.missing + " · invalid: " + d.in_scope.invalid +
        " · distinct: " + f.cardinality);
      if (f.range) {
        node(body, "p", "Range: [" + f.range.min + ", " + f.range.max + "] (median " + f.range.median + ")");
      } else if (f.top_categories.length) {
        node(body, "p", "Top values: " + f.top_categories.slice(0, 5).map(([v, n]) => String(v) + " (" + n + ")").join(", "));
      }
      if (f.ambiguity.length) node(body, "p", "Ambiguity: " + f.ambiguity.join(", "));
    }
  }
  node(box, "small", pf.summary.guardrails.join(" "));
}
function renderOverviewAccordions(panel, r) {
  const sumDetails = details(panel,"Quality summary · "+(r.summary.spatial_summary
    ? r.summary.spatial_summary.components.total_with_candidates+" candidate components · "+r.summary.spatial_summary.cases.no_candidate_records+" no candidate"
    : r.summary.case_count+" cases"));
  sumDetails.id = "summaryPanel";
  const defaultSumOpen = !triageFocus && (!selected || r.facts.length===0);
  sumDetails.open = panelOpen.summary !== null ? panelOpen.summary : defaultSumOpen;
  sumDetails.firstElementChild.addEventListener("click", () => { panelOpen.summary = !sumDetails.open; });
  renderQualitySummary(sumDetails, r.summary);
  renderPreflightPanel(panel, view.preflight);
}
function renderSelectedCaseSection(panel, p, s, r) {
  if (!selected) { node(panel,"p","No review cases"); return; }
  const c=r.cases.find(x=>x.id===selected);
  node(panel,"h2",selected+" · "+c.relation.replaceAll("_"," "));
  node(panel,"p",c.relation==="no_candidate"
    ? "No spatial candidate · does not prove missing data"
    : "Spatial correspondence candidate · geometric overlap does not establish entity identity");
  if (c.warnings.length) node(panel,"strong",c.warnings.join(" · "));
  dump(panel,"Overlap & members",{members:c.members,intersections:r.intersections.filter(edge=>
    slots.some(slot=>c.members[slot].includes(edge[slot])))});
  const caseFacts = r.facts.filter(x=>x.case_id===selected);
  if (!caseFacts.length) {
    node(panel,"p","Geometry-only mode · 0 attribute evaluations. Open Explore to optionally pair fields.");
  }
  for (const f of caseFacts) {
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
    cases(false);
  }
  state.onchange=record;
  note.oninput=()=>{if(state.value==="Not reviewed") state.value="Needs investigation";record();};
  node(panel,"small","Review does not establish scientific correctness.");
  if (historicalReviews.length) {
    dump(panel,"Historical reviews (previous snapshots · read-only)",historicalReviews);
  }
}
function evidence() {
  const panel=$("side"), p=view.project, s=p.snapshot, r=s.result;
  panel.replaceChildren();
  panel.scrollTop=0;
  if (stale) node(panel,"h3","Historical · "+stale);
  if (triageFocus && selected) {
    renderSelectedCaseSection(panel, p, s, r);
    renderOverviewAccordions(panel, r);
    dump(panel,"Snapshot · "+s.sha256.slice(0,12),{objective:s.objective,sha256:s.sha256,sources:r.metadata.sources,
      configuration:r.metadata.configuration});
  } else {
    renderOverviewAccordions(panel, r);
    dump(panel,"Snapshot · "+s.sha256.slice(0,12),{objective:s.objective,sha256:s.sha256,sources:r.metadata.sources,
      configuration:r.metadata.configuration});
    renderSelectedCaseSection(panel, p, s, r);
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
      savedReviewsDigest = "{}";
    } else {
      savedReviewsDigest = canonicalReviews(data.project?.reviews || {});
    }
  }
  prior=data.project;
  view=data;
  triageFocus = false;
  stale=data.status==="current"?"":data.status;
  const p=data.project;
  selected=p?.selected;
  if (restore || syncSettings) {
    $("objective").value=p.snapshot.objective;
    if (!stale) settings(p.snapshot.result.metadata.configuration);
  }
  page("compare");
  document.querySelectorAll("#rows > details").forEach((d,i)=>d.open=p.snapshot.result.metadata.configuration.mapping.mappings[i]?.confirmation==="pending");
  $("settings").parentElement.scrollTop=0;
  $("find").value="";
  $("filterRelation").value="all";
  $("filterReview").value="all";
  if (selected) {
    const idx = p.snapshot.result.cases.findIndex(c => c.id === selected);
    listOffset = idx >= 0 ? Math.floor(idx / PAGE_SIZE) * PAGE_SIZE : 0;
  } else {
    listOffset = 0;
  }
  cases(false); evidence(); draw();
  const sum=p.snapshot.result.summary, sp=sum.spatial_summary;
  const geomText = sp
    ? sp.pairs.threshold_candidates+" candidate pairs · "+sp.components.total_with_candidates+" candidate components · "+sp.cases.no_candidate_records+" no candidate"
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
  message(stale?"Historical only · "+stale+" · Import both original layers and rebind":
    geomText+" · "+attrText+revNote+" · save project under Deliver",!!stale || reviewConflicts.length > 0);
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
function updateExportCount() {
  if (!view?.project) return;
  const all = view.project.snapshot.result.cases;
  const filtered = filteredCases();
  const scope = $("exportScope").value;
  const list = scope === "filtered" ? filtered : all;
  const pCount = list.reduce((n, c) => n + c.members.alkis.length, 0);
  const cCount = list.reduce((n, c) => n + c.members.osm.length, 0);
  const relLabel = $("filterRelation").selectedOptions[0]?.textContent || $("filterRelation").value;
  const revLabel = $("filterReview").selectedOptions[0]?.textContent || $("filterReview").value;
  const q = $("find").value.trim();
  const filterActive = $("filterRelation").value !== "all" || $("filterReview").value !== "all" || Boolean(q);
  $("exportFilterState").textContent = "Active list filter: Relation = " + relLabel +
    " · Review = " + revLabel + (q ? ' · Search = "' + q + '"' : "") +
    " (" + filtered.length + " of " + all.length + " cases match)";
  $("exportCount").textContent = "Will export (" + (scope === "filtered" ? "Current filtered cases" : "All cases") +
    "): " + list.length + " cases · " + pCount + " primary · " + cCount + " comparison features" +
    (scope === "filtered" && !filterActive ? " (no filter active — exports all cases)" : "");
}
async function download(kind) {
  if (stale) throw Error("Recompute before export");
  const p=view.project;
  const payload = {kind,snapshot:p.snapshot.sha256,reviews:p.reviews,selected};
  if (historicalReviews.length) payload.history = historicalReviews;
  if (["gpkg","csv_features","csv_pairs"].includes(kind)) {
    const scope = $("exportScope").value;
    payload.export_scope = scope;
    if (scope === "filtered") payload.case_ids = filteredCases().map(c => c.id);
  }
  const result=await api("deliver",payload);
  const link=document.createElement("a");
  const filenames = {
    project: "generic-project.json",
    evidence: "generic-evidence.json",
    markdown: "generic-markdown.md",
    summary_markdown: "generic-summary.md",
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
  if (kind==="project") savedReviewsDigest = canonicalReviews(p.reviews);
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
  if (loaded.size!==2) return run(async()=>{ throw Error("Open both layers first"); });
  const objective = $("objective").value.trim() || DEFAULT_GEOM_OBJECTIVE;
  const cfg = prior?.snapshot?.result?.metadata?.configuration;
  const sameRule = Boolean(cfg && Object.keys(defaults).every(k => cfg.rule?.[k] === defaults[k]));
  const sameScopes = Boolean(cfg && roles.every(r => cfg.scopes?.[r]?.mode === "all"));
  const sameAoi = Boolean(cfg && (cfg.aoi?.sha256 || null) === (activeAoi?.sha256 || null));
  const sameGeomDefaults = Boolean(!stale && cfg && sameAoi && cfg.mapping.mappings.length===0 &&
    sameRule && sameScopes && prior.snapshot.objective===objective);
  if (!sameGeomDefaults && (await promptUnsaved("Running geometry-first correspondence with changed settings or sources will create a new snapshot.")) === "cancel") {
    return;
  }
  run(async()=>{
    $("objective").value = objective;
    const payload = {objective, rows:[], rule:defaults,
      scopes:{primary:{mode:"all"},comparison:{mode:"all"}}};
    if (activeAoi) payload.aoi = activeAoi;
    const data = await api("compare", payload);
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
  $("aoiFile").value = "";
  const res = await api("aoi_upload", {name: f.name, text, crs: $("aoiCrs").value.trim()});
  activeAoi = res.aoi;
  syncAoiUi();
  if (view?.project) invalidate("AOI changed");
  message("AOI validated (" + activeAoi.crs + ") · click " +
    (screen === "import" ? "Check spatial correspondence" : "Compare candidates") + " to apply");
});
$("aoiDrawBtn").onclick=()=>{
  if (!map || !view?.map?.bounds) return message("Map preview is not loaded yet. Click 'Explore fields (optional)' or 'Check spatial correspondence' first, then draw a rectangle on the map.", true);
  message("Drag a rectangle on the map to define the common study area (AOI)");
  map.setBoxDraw(bounds => run(async()=>{
    const res = await api("aoi_bbox", {bounds});
    activeAoi = res.aoi;
    syncAoiUi();
    if (view?.project) invalidate("AOI changed");
    message("Map AOI rectangle validated (OGC:CRS84) · click Compare candidates to apply");
  }));
};
$("aoiClearBtn").onclick=()=>{
  activeAoi = null;
  $("aoiMode").value = "all_sources";
  syncAoiUi();
  if (view?.project) invalidate("AOI cleared");
  message("AOI cleared · " + (screen === "import" ? "All sources ready" : "click Compare candidates to restore All sources"));
};
$("add").onclick=()=>{pair();invalidate("New mapping");};
$("run").onclick=async()=>{
  if (stale && (await promptUnsaved("Recomputing with modified settings will create a new snapshot; prior reviews will not transfer.")) === "cancel") {
    return;
  }
  run(async()=>accept(await api("compare",request())));
};
$("compare").onclick=()=>{
  if (!view?.project) return message("Check spatial correspondence or explore fields first",true);
  page("compare");evidence();
};
$("deliver").onclick=()=>{
  if (!view?.project || stale) return message("Current comparison required · rebind or recompute",true);
  page("deliver"); evidence();
  updateExportCount();
  const s=view.project.snapshot.result.summary;
  $("totals").replaceChildren();
  renderQualitySummary($("totals"), s);
  dump($("totals"),"Population & exclusions (raw JSON)",s);
};
$("exportScope").onchange=updateExportCount;
for (const kind of ["project","markdown","evidence"])
  $(kind==="project"?"save":kind).onclick=()=>run(()=>download(kind));
$("summaryMarkdown").onclick=()=>run(()=>download("summary_markdown"));
$("exportGpkg").onclick=()=>run(()=>download("gpkg"));
$("exportCsvFeatures").onclick=()=>run(()=>download("csv_features"));
$("exportCsvPairs").onclick=()=>run(()=>download("csv_pairs"));
$("project").onchange=async()=>{
  if (!$("project").files.length) return;
  if ((await promptUnsaved("Opening another project will replace the active workspace.")) === "cancel") {
    $("project").value="";
    return;
  }
  run(async()=>{
    const text=await $("project").files[0].text();
    $("project").value="";
    const result=await api("reopen",{text});
    savedText=text;accept(result,true);
  });
};
$("rebind").onclick=()=>run(async()=>accept(await api("reopen",{text:savedText}),true));
$("find").oninput=()=>cases(true);
$("filterRelation").onchange=()=>cases(true);
$("filterReview").onchange=()=>cases(true);
$("prevPage").onclick=()=>{ listOffset = Math.max(0, listOffset - PAGE_SIZE); cases(false); };
$("nextPage").onclick=()=>{ listOffset += PAGE_SIZE; cases(false); };
$("clearAndLocate").onclick=()=>{
  $("filterRelation").value="all";
  $("filterReview").value="all";
  $("find").value="";
  listOffset = 0;
  cases(false);
  if (selected) choose(selected);
};
for (const s of slots) $(s).onchange=()=>map?.drawSoon();
$("fit").onclick=()=>map.fit(view.map.bounds,40);
$("plus").onclick=()=>map.zoom(1.5);
$("minus").onclick=()=>map.zoom(1/1.5);
$("locate").onclick=()=>locateCase(true);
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
