"use strict";
(() => {
  const panel=$("thresholdPanel"), detail=$("thresholdDetails"), schemes=$("thresholdSchemes"), results=$("thresholdResults"), legend=$("thresholdLegend");
  let report=null, alternative=0, mapOn=false, baselineKey=null, selectedFeature=null;
  const T=(en,zh)=>I18N.pair(en,zh);
  const fields=[["iou","IoU","IoU"],["larger_fraction","Larger ratio","较大覆盖率"],["smaller_fraction","Smaller ratio","较小覆盖率"]];
  const labels={
    unchanged:T("Unchanged","无变化"), added:T("Added links","新增候选"), removed:T("Removed links","移除候选"), mixed:T("Added + removed","新增及移除"),
    relation_changed:T("Component relation changed","关系类别变化"), competition_changed:T("Competition changed","竞争变化"),
    one_to_one:T("1:1","1:1"),one_to_many:T("1:N","1:N"),many_to_one:T("N:1","N:1"),ambiguous_many_to_many:T("N:N","N:N"),no_candidate:T("No candidate","无候选")
  };
  const colors={added:"#087c78",removed:"#b74b26",mixed:"#8253a6",relation_changed:"#aa7b09",competition_changed:"#aa7b09"};
  const rule=()=>view?.project?.snapshot?.result?.metadata?.configuration?.rule;
  const good=()=>!!view?.project&&!stale&&screen==="compare";
  function baseline() {
    const r=rule();
    if(!r)return;
    const root=$("thresholdBase"); root.replaceChildren();
    node(root,"strong",T("Current baseline","当前基准"));
    node(root,"p",T(`IoU ${r.iou} · max ${r.larger_fraction} · min ${r.smaller_fraction} · ≥ ${r.min_area_m2} m²`,
      `IoU ${r.iou} · 大 ${r.larger_fraction} · 小 ${r.smaller_fraction} · ≥ ${r.min_area_m2} m²`));
  }
  function rawRules() {
    return [...schemes.children].map(c=>{
      const row={min_area_m2:rule().min_area_m2};
      for(const i of c.querySelectorAll("input")) {
        if(i.value.trim()===""||!i.checkValidity())throw Error("Invalid spatial thresholds");
        row[i.dataset.key]=Number(i.value);
      }
      return row;
    });
  }
  function invalidate() {
    report=null;mapOn=false;selectedFeature=null;legend.hidden=true;
    results.hidden=true;results.replaceChildren();document.querySelector("main").classList.remove("threshold-mode");map?.drawSoon();
  }
  function renumber() {
    [...schemes.children].forEach((c,i)=>I18N.set(c.querySelector("strong"),T("Scheme "+(i+1),"方案 "+(i+1))));
    $("thresholdAdd").disabled=schemes.children.length>=3;
    $("thresholdRun").disabled=!schemes.children.length;
  }
  function add(row) {
    if(schemes.children.length>=3)return;
    const box=node(schemes,"div");box.className="threshold-scheme";
    const head=node(box,"div");head.className="threshold-scheme-head";node(head,"strong","");
    const remove=node(head,"button",T("Remove","移除"));remove.type="button";remove.onclick=()=>{box.remove();renumber();invalidate();};
    const grid=node(box,"div");grid.className="threshold-fields";
    for(const [key,en,zh] of fields) {
      const lab=node(grid,"label",T(en,zh));const i=node(lab,"input");i.type="number";i.min=0;i.max=1;i.step="any";i.required=true;i.dataset.key=key;i.value=row[key];i.oninput=invalidate;
    }
    renumber();invalidate();
  }
  function distinctDefaults() {
    const r=rule();
    if(!r)return;
    const candidates=[{...r,iou:r.iou===.8?.9:.8},
      {...r,iou:.85,larger_fraction:.9,smaller_fraction:.75},
      {...r,iou:.95,larger_fraction:.95,smaller_fraction:.9}];
    const unique=candidates.filter((v,i)=>!fields.every(([k])=>v[k]===r[k])&&
      !candidates.slice(0,i).some(u=>fields.every(([k])=>u[k]===v[k])));
    unique.slice(0,2).forEach(add);
  }
  function reset() {invalidate();baselineKey=null;schemes.replaceChildren();detail.open=false;renumber();}
  function sync() {
    panel.hidden=$("thresholdOpen").hidden=!good();
    if(!good()) {legend.hidden=true;document.querySelector("main").classList.remove("threshold-mode");return;}
    const key=view.project.snapshot.sha256;
    if(baselineKey!==key){reset();baselineKey=key;baseline();distinctDefaults();}
    if(report) renderLegend();
  }
  function openPanel() {
    if(!good())return;
    if(document.querySelector("main").classList.contains("map-focused"))setMapFocus(false);
    detail.open=true;panel.scrollIntoView({block:"start"});detail.querySelector("summary").focus();
  }
  $("thresholdOpen").onclick=openPanel;
  $("thresholdAdd").onclick=()=>add({...rule(),iou:.95,larger_fraction:.95,smaller_fraction:.9});
  function payload(){return{snapshot:view.project.snapshot.sha256,draft:request()};}
  function selectedAlt(){return report?.alternatives[alternative];}
  function active(){return !!report&&mapOn&&good();}
  function overlay(){
    if(!active())return null;
    return Object.keys(colors).map(k=>({status:"sens_"+k,members:Object.fromEntries(slots.map(s=>[s,
      selectedAlt().features.filter(f=>f.slot===s&&f.status===k).map(f=>f.uid)]))}));
  }
  function renderLegend(){
    legend.replaceChildren();legend.hidden=!active();
    document.querySelector("main").classList.toggle("threshold-mode",active());
    if(!active()){map?.drawSoon();return;}
    node(legend,"b",T("Scheme "+(alternative+1)+" vs baseline · candidate changes","方案 "+(alternative+1)+" 对比基准 · 候选变化"));
    for(const [key,c] of Object.entries(colors)){
      if(!(selectedAlt().feature_counts[key]>0))continue;
      const span=node(legend,"span");const dot=node(span,"i");dot.style.backgroundColor=c;
      I18N.append(span,labels[key]);node(span,"b",String(selectedAlt().feature_counts[key]));
    }
    if(!Object.keys(colors).some(k=>selectedAlt().feature_counts[k]))node(legend,"span",T("No changes","无变化"));
    node(legend,"span",T("Turn off highlight to return to baseline review.","取消高亮后返回基准复核。"));
    map?.drawSoon();
  }
  function displaySelected(){
    const target=$("thresholdPick");if(!target)return;
    target.replaceChildren();
    if(!selectedFeature){node(target,"p",T("Select a polygon on the change map.","点击差异地图中的面。"));return;}
    const f=selectedAlt().features.find(f=>f.uid===selectedFeature.uid&&f.slot===selectedFeature.slot);
    if(!f)return;
    node(target,"strong",T(f.slot==="alkis"?"Primary":"Comparison",f.slot==="alkis"?"主图层":"对比图层"));
    node(target,"p",String(f.source_id?.integer_decimal??f.source_id??f.uid),true);
    node(target,"small",f.uid,true);
    const line=node(target,"p");I18N.append(line,labels[f.baseline_relation]);line.append(" → ");I18N.append(line,labels[f.alternative_relation]);
    node(target,"p",T(`Links: +${f.added_partners.length} / −${f.removed_partners.length}`,`候选关系：+${f.added_partners.length} / −${f.removed_partners.length}`));
    const links=details(target,T("Stable partner keys","稳定候选编号"));
    node(links,"pre",JSON.stringify({baseline:f.baseline_partners,alternative:f.alternative_partners},null,2));
  }
  function selectHit(hits){
    if(!hits.length){selectedFeature=null;displaySelected();return;}
    const old=hits.findIndex(h=>h.source===selectedFeature?.slot&&h.id===selectedFeature?.uid);
    const h=hits[(old+1)%hits.length];selectedFeature={slot:h.source,uid:h.id};displaySelected();
    detail.open=true;$("thresholdPick").scrollIntoView({block:"nearest"});
  }
  function table(parent,header,rows) {
    const t=node(parent,"table");t.className="threshold-table";
    const tr=node(node(t,"thead"),"tr");header.forEach(v=>node(tr,"th",v));
    const body=node(t,"tbody");rows.forEach(row=>{const tr=node(body,"tr");row.forEach(v=>node(tr,"td",v));});
  }
  function render() {
    results.hidden=false;results.replaceChildren();
    const card=node(results,"div");card.className="threshold-result-card";
    node(card,"strong",T("Candidate sensitivity","候选敏感性"));
    node(card,"p",T("Not matching accuracy. Baseline review notes stay unchanged.","不代表匹配准确率。基准复核备注保持不变。"));
    const all=[report.baseline,...report.alternatives];
    const metrics=[
      [T("Candidate links","候选关系"),a=>a.edges],[T("1:1 groups","一对一组"),a=>a.components.one_to_one],
      [T("1:N groups","一对多组"),a=>a.components.one_to_many],[T("N:1 groups","多对一组"),a=>a.components.many_to_one],
      [T("N:N groups","多对多组"),a=>a.components.ambiguous_many_to_many],
      [T("No candidate records","无候选记录"),a=>a.no_candidate],
      [T("Competing groups/records","竞争组/记录"),a=>a.components.competing_below_threshold],
      [T("Added links","+ 候选"),a=>a.edge_counts?.added??0],[T("Removed links","− 候选"),a=>a.edge_counts?.removed??0]
    ];
    table(card,[T("Metric","指标"),T("Base","基准"),...report.alternatives.map(a=>a.label)],
      metrics.map(([label,fn])=>[label,...all.map(a=>String(fn(a)))]));
    node(card,"small",T(`Same ${report.baseline.raw_intersections} intersecting pairs · ${report.baseline.layers.primary.in_scope} primary / ${report.baseline.layers.comparison.in_scope} comparison features`,
      `相同 ${report.baseline.raw_intersections} 原始相交对 · 主图层 ${report.baseline.layers.primary.in_scope} / 对比 ${report.baseline.layers.comparison.in_scope} 个要素`));
    const label=node(card,"label",T("Map alternative","地图方案"));const select=node(label,"select");
    report.alternatives.forEach((a,i)=>{const o=new Option(a.label,String(i));select.add(o);});select.value=String(alternative);
    select.onchange=()=>{alternative=Number(select.value);selectedFeature=null;render();};
    const toggleLab=node(card,"label");const cb=node(toggleLab,"input");cb.type="checkbox";cb.checked=mapOn;I18N.append(toggleLab,T(" Highlight change map"," 高亮变化地图"));
    cb.onchange=()=>{mapOn=cb.checked;renderLegend();};
    const pick=node(card,"div");pick.id="thresholdPick";pick.className="threshold-pick";displaySelected();
    const d=details(card,T("Feature relation transitions","要素关系变化"));
    table(d,[T("Layer","图层"),T("From","基准"),T("To","方案"),T("Count","数量")],
      selectedAlt().transitions.map(t=>[T(t.slot==="alkis"?"Primary":"Comp.",t.slot==="alkis"?"主":"对比"),labels[t.before],labels[t.after],String(t.count)]));
    const downloads=node(card,"div");downloads.className="export-actions";
    for(const [kind,en,zh] of [["json","Evidence JSON","证据 JSON"],["features","Features CSV","要素 CSV"],["edges","Links CSV","关系 CSV"],["geojson","Map GeoJSON","地图 GeoJSON"]]){
      const b=node(downloads,"button",T(en,zh));b.type="button";b.onclick=()=>run(async()=>{
        if(!good()||!report)throw Error("Stale sensitivity baseline");
        const out=await api("threshold_export",{...payload(),rules:rawRules(),report_sha256:report.sha256,kind,label:selectedAlt().label});
        const link=document.createElement("a");link.download="threshold-sensitivity-"+kind+(kind==="json"?".json":kind==="geojson"?".geojson":".csv");
        link.href=URL.createObjectURL(new Blob([out.text],{type:out.mime+";charset=utf-8"}));link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
        message(T("Sensitivity evidence downloaded","敏感性证据已下载"));
      });
    }
    renderLegend();
  }
  function acceptReport(r){report=r;alternative=0;mapOn=true;selectedFeature=null;render();}
  $("thresholdRun").onclick=()=>run(async()=>{
    if(!good())throw Error("Stale sensitivity baseline");
    const rules=rawRules();invalidate();
    const out=await api("threshold_sensitivity",{...payload(),rules});
    acceptReport(out.report);message(T("Sensitivity computed; baseline reviews unchanged","敏感性分析完成；基准复核未改变"));
  });
  $("thresholdReopen").onchange=()=>run(async()=>{
    const f=$("thresholdReopen").files[0];$("thresholdReopen").value="";
    if(!f||!good())return;
    if(f.size>28*1024*1024)throw Error("Sensitivity evidence exceeds the limit");
    invalidate();
    const out=await api("threshold_reopen",{...payload(),text:await f.text()});
    schemes.replaceChildren();out.report.alternatives.forEach(a=>add(a.rule));acceptReport(out.report);
    message(T("Sensitivity evidence recomputed and verified","敏感性证据已重新计算并核验"));
  });
  window.thresholdSensitivity={sync,reset,invalidate,active,overlay,selectHit};
  sync();
})();
