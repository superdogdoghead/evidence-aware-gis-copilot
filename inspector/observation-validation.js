"use strict";
window.ObservationValidation=(()=>{
const words=Object.fromEntries(`mapHeading|Observation error map|观测误差地图
mapBack|Back to allocation map|返回分配地图
showMap|Show error map|查看误差地图
title|Validate against observations|用观测值验证分配结果
subtitle|Current result → held-out values → errors|当前结果 → 留出观测 → 误差
select|Select…|请选择…
targetId|Target stable ID (not row order)|目标稳定 ID（非行号）
method|Current estimate model|当前估计模型
uniform|Uniform area|均匀面积法
aux|Auxiliary weighted|辅助权重法
csv|Observation CSV (UTF-8; keep ID and value)|观测 CSV（UTF-8，含 ID 与数值）
obsId|Observation ID column|观测 ID 列
obsValue|Observation value column|观测数值列
estUnit|Estimate unit|估计单位
obsUnit|Observation unit (must match)|观测单位（须一致）
estDate|Estimate date / period|估计日期 / 时段
obsDate|Observation date / period (must match)|观测日期 / 时段（须一致）
reference|Observation source / reference and comparable meaning|观测来源 / 依据及可比含义
relationship|Relationship to model input / fitting|观测与模型输入 / 拟合的关系
independent|Independent observations (declared)|独立观测（声明）
same|Same-source / internal check only|同源 / 仅内部校核
unknown|Unknown independence|独立性未知
coverage|Minimum source coverage (%) — default full|最低源区覆盖率（%），默认完整覆盖
confirm|I confirm matching spatial support, additive meaning, units and period; these observations were not used to fit this estimate.|我确认空间支撑、可加含义、单位与时段一致；观测未用于拟合此估计。
run|Validate current estimate →|验证当前估计 →
reopen|Reopen saved validation|重新核验已保存的验证
saved|Saved evidence JSON|已保存证据 JSON
restore|Restore settings|恢复设置
verify|Recompute and verify|重新计算并核验
results|Observation comparison|观测对照
mae|MAE|MAE 平均绝对误差
rmse|RMSE|RMSE 均方根误差
bias|Bias|Bias 平均偏差
mare|Mean absolute relative error|平均绝对相对误差
rank|Ranked cases|误差案例排行
scored|Scored|参与计算
excluded|Excluded|未参与计算
all|All targets|所有目标
id|Target ID|目标 ID
estimate|Estimate|估计
observed|Observation|观测
signed|Error|偏差
relative|Abs. rel.|绝对相对误差
coverageShort|Coverage|覆盖率
status|Status|状态
json|Evidence JSON|证据 JSON
exportCsv|Validation CSV|验证 CSV
geo|Error GeoJSON|误差 GeoJSON
hashes|Reproducibility fingerprints|复核指纹
original|Original feature ID|原始要素 ID
none|No file selected|未选择文件
bound|Current allocation verified on every request|每次请求重新核验当前分配
ready|Upload observations and confirm comparability.|导入观测并确认可比性。
stale|Inputs changed. Recompute before exporting.|数据或设置变化，重新验证后才能导出。
working|Recomputing allocation and matching IDs locally…|正在本地重算分配并匹配 ID…
done|Validation computed.|验证完成。
verified|Saved validation recomputed and matched.|已重算并匹配保存的验证。
blocked|Blocked: |已阻断：
scoredCount|scored targets|参与计算目标
no_source_support|No source support|无源区支撑
below_coverage|Below coverage threshold|低于覆盖阈值
missing_observation|Missing observation|缺少观测
nativeMap|Red = overestimate · Blue = underestimate · Grey = excluded; WGS84 preview|红 = 高估 · 蓝 = 低估 · 灰 = 排除；WGS84 预览
notIndependent|Internal comparison only; independence not established. No external accuracy claim.|仅内部对照；未建立独立性，不代表外部精度。
declaredIndependent|Independent source declared by user; not authenticated. Metrics apply to the scored sample only.|用户声明独立来源但未认证；指标仅对当前参与计算样本有效。
partial|Partial coverage: contributions may not represent the whole zone.|允许部分覆盖时，已知贡献可能不代表完整目标区。
relativeZero|Zero observations excluded from relative error only|零观测只从相对误差排除
unmatched|Observation IDs outside target set|观测中未匹配目标的 ID
missingAny|Targets with missing observation|缺少观测的目标
notShown|First 100 rows shown, full evidence exported.|显示前100行；完整结果见证据文件。`.split("\n").map(row=>{let [k,en,zh]=row.split("|");return [k,[en,zh]]}));
const q=id=>document.getElementById(id);let provider=null,bound=null,current=null,observation=null,saved=null,token=0,loadToken=0,savedToken=0,phase="ready",error="",busy=false,selected=null,mapActive=false;
const tr=k=>words[k]?.[document.documentElement.lang==="zh-CN"?1:0]??k;
const fmt=v=>v==null?"—":Number(v).toLocaleString(document.documentElement.lang,{maximumFractionDigits:4});
const pct=v=>v==null?"—":(100*v).toFixed(2)+"%";
const inputs=["validationTargetId","validationVariant","validationObsId","validationObsValue","validationEstimateUnit","validationObsUnit","validationEstimateDate","validationObsDate","validationReference","validationRelationship","validationCoverage"];
function invalidate(reset=true){token++;if(current||busy)phase="stale";else phase="ready";current=null;busy=false;error="";selected=null;mapActive=false;if(reset)q("validationConfirm").checked=false}
function bind(next){
 const key=next?.sha??null;if(key===bound)return;
 bound=key;invalidate();q("observationValidation").open=false;
 let sel=q("validationTargetId");sel.replaceChildren();let empty=new Option(tr("select"),"");empty.dataset.v="select";sel.add(empty);
 if(!next)return;
 let ids=new Option(tr("original"),"feature_id");ids.dataset.v="original";sel.add(ids);
 let fields=new Set();for(let row of next.targets)for(let [k,v] of Object.entries(row.properties??{}))if(typeof v==="string"||Number.isSafeInteger(v))fields.add(k);
 for(let field of [...fields].sort())sel.add(new Option(field,"property:"+field));
 sel.value="";
 q("validationEstimateUnit").value=next.unit??"";q("validationEstimateUnit").readOnly=!!next.unit;
 q("validationVariant").querySelector('[value="auxiliary"]').disabled=next.variant!=="auxiliary";q("validationVariant").value=next.variant==="auxiliary"?"auxiliary":"uniform";
}
function mapMode(){const visible=!!current&&!busy&&mapActive&&!!provider?.();q("validationMapDock").hidden=!visible;document.body.classList.toggle("validation-map-active",visible);}
function sync(){
 if(!provider)return;let next=provider();bind(next);q("observationValidation").hidden=!next;
 document.querySelectorAll("[data-v]").forEach(el=>el.textContent=tr(el.dataset.v));mapMode();
 if(!next){q("validationResults").hidden=true;for(let id of ["validationRun","validationVerify","validationRestore","validationJSON","validationCSV","validationGeo"])q(id).disabled=true;return;}
 q("validationBinding").textContent=tr("bound")+" · "+next.sha.slice(0,12);
 q("validationFileName").textContent=observation?.name??tr("none");q("validationSavedName").textContent=saved?.name??tr("none");
 let ready=!!observation&&inputs.every(id=>q(id).value.trim())&&Number(q("validationCoverage").value)>0&&Number(q("validationCoverage").value)<=100&&q("validationConfirm").checked;
 q("validationRun").disabled=!ready||busy;q("validationVerify").disabled=!ready||busy||!saved;q("validationRestore").disabled=!saved||busy;
 q("validationStatus").textContent=tr(phase)+error;q("validationResults").hidden=!current||busy;
 for(let id of ["validationJSON","validationCSV","validationGeo"])q(id).disabled=!current||busy;
 if(current&&!busy)render();
}
function edit(){invalidate();sync()}
async function readFile(file,max){if(file.size>max)throw Error("File exceeds size limit");return new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer())}
async function load(kind){let el=q(kind==="obs"?"validationFile":"validationSaved"),file=el.files[0],local=kind==="obs"?++loadToken:++savedToken; if(kind==="obs")observation=null;else saved=null;invalidate();sync();if(!file)return;
 try{let raw=await readFile(file,kind==="obs"?4*1024*1024:20*1024*1024);if(local!==(kind==="obs"?loadToken:savedToken))return;if(kind==="obs")observation={raw,name:file.name};else saved={raw,name:file.name};invalidate();sync()}catch(e){if(local===(kind==="obs"?loadToken:savedToken)){phase="blocked";error=e.message;sync()}}}
function config(){
 let id=q("validationTargetId").value;
 return {id_kind:id==="feature_id"?"feature_id":"property",target_id_field:id==="feature_id"?null:id.slice(9),observation_id_column:q("validationObsId").value.trim(),observation_value_column:q("validationObsValue").value.trim(),estimate_unit:q("validationEstimateUnit").value.trim(),observation_unit:q("validationObsUnit").value.trim(),estimate_date:q("validationEstimateDate").value.trim(),observation_date:q("validationObsDate").value.trim(),observation_reference:q("validationReference").value.trim(),relationship:q("validationRelationship").value,minimum_coverage:Number(q("validationCoverage").value)/100,variant:q("validationVariant").value,confirmed:q("validationConfirm").checked};
}
async function run(reopen=false){
 let next=provider();if(!next||!observation)return;let local=++token,key=next.sha;busy=true;current=null;selected=null;phase="working";error="";sync();
 try{let request={mode:next.mode,payload:next.payload,expected_sha:key,observation_raw:observation.raw,config:config()},res=await fetch(reopen?"/api/observation-validation-reopen":"/api/observation-validation",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(reopen?{request,evidence:saved.raw}:request)}),body=await res.json();
 if(local!==token||provider()?.sha!==key)return;if(!res.ok)throw Error(body.error||"Validation failed");current=body;mapActive=true;phase=reopen?"verified":"done";selected=body.result.rows.find(r=>r.status==="scored")?.target_key??null;
 }catch(e){if(local===token){phase="blocked";error=e.message;current=null}}finally{if(local===token){busy=false;sync()}}
}
function restore(){try{let c=JSON.parse(saved.raw).config;if(!c)throw Error("Settings missing");let vals={validationTargetId:c.id_kind==="feature_id"?"feature_id":"property:"+c.target_id_field,validationVariant:c.variant,validationObsId:c.observation_id_column,validationObsValue:c.observation_value_column,validationEstimateUnit:c.estimate_unit,validationObsUnit:c.observation_unit,validationEstimateDate:c.estimate_date,validationObsDate:c.observation_date,validationReference:c.observation_reference,validationRelationship:c.relationship,validationCoverage:c.minimum_coverage*100};for(let [id,v] of Object.entries(vals))if(!q(id).readOnly)q(id).value=String(v??"");edit()}catch(e){invalidate();phase="blocked";error=e.message;sync()}}
function save(key,name,mime){if(!current||busy||provider()?.sha!==bound)return;let a=document.createElement("a"),uri=URL.createObjectURL(new Blob([current[key]],{type:mime}));a.href=uri;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(uri),2000)}
function render(){let r=current.result,m=r.metrics,c=r.counts;
 q("validationN").textContent=m.scored+" / "+c.targets+" "+tr("scoredCount");q("validationDockMetrics").textContent=m.scored+" / "+c.targets+" "+tr("scoredCount")+" · MAE "+fmt(m.mae)+" · RMSE "+fmt(m.rmse)+" · Bias "+fmt(m.bias)+" · "+tr("mare")+" "+pct(m.mean_absolute_relative_error);
 for(let [id,v] of Object.entries({validationMAE:fmt(m.mae),validationRMSE:fmt(m.rmse),validationBias:fmt(m.bias),validationMARE:pct(m.mean_absolute_relative_error)}))q(id).textContent=v;
 q("validationLimit").textContent=(r.config.relationship==="independent"?tr("declaredIndependent"):tr("notIndependent"))+(r.config.minimum_coverage<1?" "+tr("partial"):"");
 q("validationLegend").textContent=tr("nativeMap")+" · "+r.config.estimate_unit+" · "+tr("relativeZero")+": "+m.zero_observation_count;
 q("validationSkipped").textContent=[tr("no_source_support")+": "+c.no_source_support,tr("below_coverage")+": "+c.below_coverage,tr("missingAny")+": "+c.missing_observation_any,tr("notShown")].join(" · ");
 q("validationUnmatched").textContent=tr("unmatched")+": "+c.unmatched_observation+(c.unmatched_observation?" · "+r.unmatched_observations.slice(0,10).map(x=>x.stable_id).join(", "):"");
 q("validationHashes").textContent="Validation: "+r.sha256+"\nAllocation: "+r.allocation_sha256+"\nDownstream: "+r.downstream_sha256+"\nObservation CSV: "+r.observation_raw_sha256+"\nAnalysis CRS: "+r.area_crs;
 let filter=q("validationFilter").value,rows=[...r.rows].filter(x=>filter==="all"||(filter==="scored"?x.status==="scored":x.status!=="scored")).sort((a,b)=>(b.absolute_error??-1)-(a.absolute_error??-1)||a.target_key.localeCompare(b.target_key));
 q("validationRows").replaceChildren();for(let row of rows.slice(0,100)){let line=document.createElement("tr");line.dataset.key=row.target_key;line.tabIndex=0;line.classList.toggle("selected",selected===row.target_key);
 for(let v of [row.stable_id,fmt(row.estimate),fmt(row.observed),fmt(row.signed_error),pct(row.relative_absolute_error),pct(row.coverage_fraction),tr(row.status)]){let td=document.createElement("td");td.textContent=v;line.append(td)}line.onclick=()=>{selected=row.target_key;render()};line.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selected=row.target_key;render()}};q("validationRows").append(line)}
 let sel=r.rows.find(x=>x.target_key===selected);q("validationSelected").hidden=!sel;if(sel)q("validationSelected").textContent=sel.stable_id+" · "+tr(sel.status)+" · "+tr("estimate")+": "+fmt(sel.estimate)+" · "+tr("observed")+": "+fmt(sel.observed)+" · "+tr("signed")+": "+fmt(sel.signed_error);
 draw();
}
let paths=[];
function polys(g){return g.type==="Polygon"?[g.coordinates]:g.coordinates}
function draw(){let r=current.result,can=q("validationMap"),ctx=can.getContext("2d"),b=[Infinity,Infinity,-Infinity,-Infinity];
 for(let row of r.rows)for(let poly of polys(row.geometry))for(let ring of poly)for(let [x,y] of ring)b=[Math.min(b[0],x),Math.min(b[1],y),Math.max(b[2],x),Math.max(b[3],y)];
 let s=Math.min((can.width-60)/Math.max(b[2]-b[0],1e-12),(can.height-60)/Math.max(b[3]-b[1],1e-12)),px=x=>(x-(b[0]+b[2])/2)*s+can.width/2,py=y=>(-y+(b[1]+b[3])/2)*s+can.height/2;
 ctx.fillStyle="#edf5f5";ctx.fillRect(0,0,can.width,can.height);let max=Math.max(0,...r.rows.map(x=>x.absolute_error??0));paths=[];
 for(let row of r.rows){let path=new Path2D();for(let poly of polys(row.geometry))for(let ring of poly){ring.forEach(([x,y],i)=>i?path.lineTo(px(x),py(y)):path.moveTo(px(x),py(y)));path.closePath()}
 let ratio=max&&row.signed_error!=null?Math.abs(row.signed_error)/max:0,color=row.status!=="scored"?"#cbd5da":row.signed_error>0?"rgba(184,62,54,"+(.20+.75*ratio)+")":row.signed_error<0?"rgba(39,102,173,"+(.20+.75*ratio)+")":"#edf6f1";
 ctx.fillStyle=color;ctx.fill(path,"evenodd");ctx.strokeStyle=row.target_key===selected?"#172b3b":"#78929c";ctx.lineWidth=row.target_key===selected?3:1.2;ctx.stroke(path);paths.push({path,key:row.target_key})}
}
function mount(get){provider=get;
 let dock=document.createElement("section");dock.id="validationMapDock";dock.className="validation-dock";dock.hidden=true;
 dock.innerHTML='<div class="topline"><h2 data-v="mapHeading"></h2><button id="validationMapBack" type="button" data-v="mapBack"></button></div><p id="validationDockMetrics" class="flow-bound"></p>';
 document.querySelector(".map-panel").prepend(dock);dock.append(q("validationMap").parentElement,q("validationLegend"),q("validationSelected"));
 let show=document.createElement("button");show.id="validationShowMap";show.type="button";show.dataset.v="showMap";q("validationResults").insertBefore(show,q("validationResults").firstChild);
 q("validationMapBack").onclick=()=>{mapActive=false;sync()};show.onclick=()=>{mapActive=true;sync();dock.scrollIntoView({block:"start"})};
for(let id of inputs)q(id).addEventListener("input",edit);
 q("validationConfirm").addEventListener("change",()=>{invalidate(false);sync()});
 q("validationFile").onchange=()=>load("obs");q("validationSaved").onchange=()=>load("saved");
 q("validationRun").onclick=()=>run();q("validationVerify").onclick=()=>run(true);q("validationRestore").onclick=restore;
 q("validationJSON").onclick=()=>save("evidence_json","observation-validation.json","application/json");
 q("validationCSV").onclick=()=>save("csv","observation-validation.csv","text/csv");
 q("validationGeo").onclick=()=>save("geojson","observation-errors.geojson","application/geo+json");
 q("validationFilter").onchange=()=>{if(current)render()};q("validationMap").onclick=e=>{if(!current)return;let can=q("validationMap"),box=can.getBoundingClientRect(),ctx=can.getContext("2d"),x=(e.clientX-box.left)*can.width/box.width,y=(e.clientY-box.top)*can.height/box.height;let hit=[...paths].reverse().find(p=>ctx.isPointInPath(p.path,x,y,"evenodd"));if(hit){selected=hit.key;render()}};
 new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});sync();
}
return {mount,sync};
})();
