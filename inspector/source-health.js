"use strict";
// Render transient local metadata only; no source bytes or per-record values here.
window.DataHealth=(()=>{
 const words={
  block:["Blocked","已阻断"],confirm:["Check before use","需确认"],info:["Information","信息"],unassessed:["Not assessed","未评估"],
  invalid_geometry:["Invalid or empty geometry; inspect or repair in a separate source.","存在无效／空几何；请检查或在另存数据中修复。"],
  missing_ids:["Rows without a stable ID; choose a documented identifier first.","缺少稳定 ID 的记录；请先选择有文档依据的标识字段。"],
  invalid_ids:["Invalid stable-ID values; use nonblank text or safe integral values.","稳定 ID 值不合格；使用非空文本或安全整数。"],
  duplicate_ids:["Rows sharing an ID; check uniqueness before linking.","共享 ID 的记录；关联前确认唯一性。"],
  missing_values:["Fields containing absent, null or blank values; confirm required schema.","包含缺失、空值或空白的字段；确认必需字段。"],
  numeric_units:["Numeric fields: confirm units and meaning from metadata; suffix is only a hint.","数值字段：以元数据确认单位和含义；字段后缀仅为提示。"],
  field_limit:["Field details limited to 60; missing-field total includes all observed names.","最多列出60个字段；缺失字段总数包含所有已观察字段。"],
  unsupported_geometry:["Unsupported, mixed or indeterminate geometry; prepare a uniform Point or Polygon FeatureCollection.","几何混合、不支持或无法确定；请准备统一的点／面 FeatureCollection。"],
  crs_unresolved:["CRS is explicitly unknown or unresolvable. Verify source metadata; do not guess an EPSG code.","CRS 明确未知或无法解析。核对源元数据，不猜测 EPSG。"],
  crs_default:["No CRS declaration: RFC 7946 longitude/latitude default. Confirm the file actually follows it.","未声明 CRS：按 RFC 7946 经纬度默认；确认原件遵循该规范。"],
  angular_units:["Geographic axes are angular, not metres. Do not treat degrees as distances or areas.","地理坐标轴为角度而非米，不能直接当作距离或面积。"],
  nonmetre_axes:["Projected axes are not metres; confirm units before any metric calculation.","投影坐标轴并非米；度量计算前确认单位。"],
  geometry_unresolved:["Geometry or coordinate transform could not be validated. Check original format and CRS.","几何或坐标转换无法验证；检查原始格式和 CRS。"],
  coordinate_range:["Coordinates failed geographic validation; inspect source CRS and coordinate range.","坐标未通过地理范围核验；请检查源 CRS 与坐标范围。"],
  duplicate_geometry:["Rows with identical normalized geometry; inspect possible duplicates.","规范化几何相同的记录；检查可能重复。"],
  extent_limit:["Extent exceeds local point-review limits; partition by study area where appropriate.","范围超出本地点面复核限制；必要时按研究区域分块。"],
  bounds_only:["Bounds use valid geometries only; they do not prove spatial coverage/completeness.","范围仅来自有效几何；不代表真实覆盖或完整性。"],
  no_valid:["No valid geometry; resolve before analysis.","没有有效几何；分析前解决。"],
  file_rejected:["File not accepted. Use UTF-8 GeoJSON Point or Polygon FeatureCollection.","文件未接受；使用 UTF-8 点／面 GeoJSON FeatureCollection。"],
  features:["Features","要素"],valid:["Valid","有效"],invalid:["Invalid","无效"],fields:["Fields","字段"],details:["Field & ID details","字段与 ID 详情"],reason:["Geometry reasons","几何问题原因"],
  id:["Check stable ID property","核查稳定 ID 字段"],topid:["Feature.id (default)","Feature.id（默认）"],required:["Required schema is not inferred. Missing = absent + null + blank; numeric units are not inferred.","不推断必需字段。缺失 = 不存在 + null + 空白；不推断数值单位。"],
  field:["Field","字段"],absent:["Absent","不存在"],null:["Null","空值"],blank:["Blank","空白"],numeric:["Numeric","数值"],hint:["Suffix hint only","仅后缀提示"],nested:["Nested","嵌套"],sourceHash:["Original SHA-256","原始 SHA-256"],
  all:["Current bound source checks","当前已绑定数据源检查"],scope:["Extent preview (schematic longitude/latitude)","范围示意（经纬度）"],single:["Single-source bounds; add a second file for an extent/schema comparison.","单源范围；加入第二份文件可检查范围和字段差异。"],none:["No validated extent yet.","尚无已验证范围。"],
  overlap:["Bounding boxes intersect. Not actual overlap or coverage.","包围盒相交；不代表实际叠加或覆盖。"],disjoint:["Bounding boxes do not intersect. Verify region and CRS before comparison.","包围盒不相交；比较前确认区域和 CRS。"],wrap:["Global/antimeridian bounds may be misleading; partition first.","全球或跨日界线范围可能误导；建议先分块。"],
  shared:["Shared field names","共同字段名"],onlyA:["Only first source","仅第一源"],onlyB:["Only second source","仅第二源"],partial:["Visible field subset only; not a full schema comparison.","仅对可见字段子集，不是完整 schema 对照。"],
  unitConflict:["Potential dimension conflict if these fields represent the same quantity; suffix hints are not units.","若这些字段指同一量，可能存在量纲冲突；字段后缀不是单位证明。"],
  noPair:["Select two local sources for pair checks; multiple-source projects are not automatically paired.","请选择两份本地原件进行双源检查；多源项目不会自动配对。"],
  clear:["Dismiss","关闭提示"],resetNeed:["Correct or replace this file. It has not been bound to analysis.","修正或替换文件；未绑定到分析。"],
  empty_geometry:["Empty geometry","空几何"],invalid_coordinate_structure:["Invalid coordinate structure","无效坐标结构"],invalid_polygon_rings:["Malformed or open polygon rings","异常或未闭合面环"],invalid_geographic_geometry:["Out-of-range geographic geometry","地理范围无效"],invalid_geometry_or_transform:["Invalid geometry or transform","几何或转换无效"],invalid_id:["Invalid feature ID","无效要素 ID"],invalid_properties:["Invalid properties","无效属性"],unsupported_geometry_type:["Unsupported geometry type","不支持几何类型"]
 };
 const tr=(k,l)=>words[k]?.[l==="zh-CN"?1:0]||k;
 const el=(tag,text,cls)=>{let n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
 function risks(h,lang,infoOnly=false){
  const host=el("div",null,"health-risks");
  for(const a of h.issues.filter(i=>infoOnly?i.level==="info":i.level!=="info").sort((a,b)=>["block","confirm","info"].indexOf(a.level)-["block","confirm","info"].indexOf(b.level))){
   const n=el("div",null,"health-risk "+a.level);n.dataset.code=a.code;n.append(el("b",tr(a.level,lang)),el("span",(a.count!=null?a.count+" · ":"")+tr(a.code,lang)));host.append(n);
  }
  return host;
 }
 function card(h,lang,onID){
  const host=el("div",null,"health-card");host.dataset.health=h.sha256;
  const nums=el("div",null,"health-numbers");
  for(const [k,v] of [["features",h.features],["valid",h.valid],["invalid",h.invalid],["fields",h.field_total]]){
   const cell=el("div");cell.append(el("strong",v==null?"—":v),el("small",tr(k,lang)));nums.append(cell);
  }
  host.append(nums);
  if(h.crs){const c=el("p",(h.role==="point"?(lang==="zh-CN"?"点":"Point"):(lang==="zh-CN"?"面":"Polygon"))+" · "+h.crs+" · "+(h.crs_kind==="projected"?(lang==="zh-CN"?"投影":"Projected"):(lang==="zh-CN"?"地理":"Geographic"))+" · "+h.axis_units.map(u=>lang==="zh-CN"?({"degree":"度","metre":"米","meter":"米","foot":"英尺","US survey foot":"美制测量英尺"}[u]||u):u).join(" / "),"health-axes");host.append(c)}
  host.append(risks(h,lang));
  const d=el("details",null,"health-details");d.append(el("summary",tr("details",lang)+" · "+h.issues.filter(i=>i.level==="info").length+" "+tr("info",lang)));d.append(risks(h,lang,true));
  if(h.invalid_reasons&&Object.keys(h.invalid_reasons).length){
   d.append(el("strong",tr("reason",lang)));for(const [k,v] of Object.entries(h.invalid_reasons))d.append(el("p",tr(k,lang)+" · "+v));
  }
  if(onID&&h.fields?.length){
   const label=el("label",tr("id",lang)),sel=el("select");sel.setAttribute("aria-label",tr("id",lang));sel.append(new Option(tr("topid",lang),""));for(const f of h.fields)sel.append(new Option(f.name,f.name));sel.value=h.ids.field??"";sel.onchange=()=>onID(sel.value||null);label.append(sel);d.append(label);
  }
  if(h.ids)d.append(el("p",tr("missing_ids",lang).split(";")[0]+" "+h.ids.missing+" · "+tr("duplicate_ids",lang).split(";")[0]+" "+h.ids.duplicate_rows));
  if(h.fields?.length){
   const wrap=el("div",null,"health-table"),table=el("table"),head=el("tr");for(const k of ["field","absent","null","blank","numeric","nested","hint"]){let th=el("th",tr(k,lang));th.scope="col";head.append(th)}const thead=el("thead");thead.append(head);table.append(thead);const body=el("tbody");
   for(const f of h.fields){const row=el("tr");for(const v of [f.name,f.absent,f.null,f.blank,f.numeric,f.nested,f.unit_hint||"—"])row.append(el("td",v));body.append(row)}table.append(body);wrap.append(table);d.append(wrap,el("p",tr("required",lang),"p-small"));
  }
  if(h.bounds)d.append(el("small",tr("scope",lang)+": "+h.bounds.map(v=>v.toFixed(5)).join(", ")));
  if(h.sha256)d.append(el("small",tr("sourceHash",lang)),el("code",h.sha256));host.append(d);return host;
 }
 function failures(host,reports,lang,dismiss){
  host.replaceChildren();if(!reports.length)return;
  for(const [key,h] of reports){const n=el("article",null,"source-card rejected");n.dataset.rejected=key;const title=el("div",null,"source-top"),b=el("button",tr("clear",lang));b.onclick=()=>dismiss(key);title.append(el("strong",h.name),b);n.append(title,el("p",tr("resetNeed",lang)));
   if(h.issues)n.append(card(h,lang,null));else n.append(el("p",tr("file_rejected",lang),"health-risk block"));if(h.message){const d=el("details",null,"health-details");d.append(el("summary",lang==="zh-CN"?"原始技术诊断":"Technical diagnostic"),el("small",h.message));n.append(d);}
   host.append(n);
  }
 }
 function overview(host,reports,lang){
  host.replaceChildren();
  const heading=el("h2",tr("all",lang));host.append(heading);
  const grid=el("div",null,"health-numbers");const n=el("div");n.append(el("strong",reports.length),el("small",lang==="zh-CN"?"已绑定":"Bound"));grid.append(n);for(const k of ["block","confirm","info"]){const n=el("div",null,k);n.append(el("strong",reports.reduce((a,r)=>a+(r.issues||[]).filter(i=>i.level===k).length,0)),el("small",tr(k,lang)));grid.append(n)}host.append(grid);
  const check=reports.filter(h=>h.source&&h.bounds);if(!check.length){host.append(el("p",tr("none",lang)));return}
  host.append(el("h3",tr("scope",lang)));if(check.length>2){host.append(el("p",tr("noPair",lang),"p-small"));return}
  const chosen=check;const ext=chosen.map(h=>h.bounds);
  if(ext.some(e=>e[2]-e[0]>180)){host.append(el("p",tr("wrap",lang)));return}
  const lo=Math.min(...ext.map(e=>e[0])),hi=Math.max(...ext.map(e=>e[2])),south=Math.min(...ext.map(e=>e[1])),north=Math.max(...ext.map(e=>e[3]));
  const scale=Math.min(284/Math.max(hi-lo,1e-12),144/Math.max(north-south,1e-12));
  const x=v=>160+(v-(lo+hi)/2)*scale,y=v=>90-((v-(south+north)/2)*scale);
  const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 320 180");svg.setAttribute("role","img");svg.setAttribute("aria-label",tr("scope",lang));svg.classList.add("health-map");
  ext.forEach((v,i)=>{const r=document.createElementNS(ns,"rect");for(const [k,a] of Object.entries({x:x(v[0]),y:y(v[3]),width:Math.max(3,x(v[2])-x(v[0])),height:Math.max(3,y(v[1])-y(v[3])),fill:i?"#e8a767":"#58b7ab","fill-opacity":.37,stroke:i?"#a65918":"#08725f","stroke-width":2,"stroke-dasharray":i?"5 3":"none"}))r.setAttribute(k,a);svg.append(r)});host.append(svg);
  chosen.forEach((h,i)=>host.append(el("small",(i?"🟠 ":"🟢 ")+h.name+" · "+h.bounds.map(v=>v.toFixed(5)).join(", "),"health-bounds")));
  if(check.length===1){host.append(el("p",tr("single",lang),"p-small"));return}
  if(check.length!==2){host.append(el("p",tr("noPair",lang),"p-small"));return}
  let [a,b]=ext;const intersects=a[0]<=b[2]&&b[0]<=a[2]&&a[1]<=b[3]&&b[1]<=a[3];const p=el("p",tr(intersects?"overlap":"disjoint",lang),"health-pair "+(intersects?"info":"confirm"));p.dataset.pair=intersects?"overlap":"disjoint";host.append(p);
  const af=check[0].fields,bf=check[1].fields,an=new Set(af.map(f=>f.name)),bn=new Set(bf.map(f=>f.name));const common=[...an].filter(n=>bn.has(n)),onlyA=[...an].filter(n=>!bn.has(n)),onlyB=[...bn].filter(n=>!an.has(n));const dd=el("details",null,"health-details");dd.append(el("summary",tr("shared",lang)+" "+common.length+" · "+tr("onlyA",lang)+" "+onlyA.length+" · "+tr("onlyB",lang)+" "+onlyB.length));for(const [k,v] of [["shared",common],["onlyA",onlyA],["onlyB",onlyB]])dd.append(el("p",tr(k,lang)+": "+(v.join(", ")||"—")));if(check.some(h=>h.field_truncated))dd.append(el("small",tr("partial",lang)));host.append(dd);
  for(const f of af.filter(f=>f.hint_stem))for(const g of bf.filter(g=>g.hint_stem)){
   if(f.hint_stem.toLowerCase()===g.hint_stem.toLowerCase()&&f.hint_dimension!==g.hint_dimension){let z=el("p",tr("unitConflict",lang)+" "+f.name+" ↔ "+g.name,"health-pair confirm");z.dataset.code="unit_hint_conflict";host.append(z)}
  }
 }
 return {card,overview,failures};
})();
