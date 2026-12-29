"use strict";
window.ObservationValidation=(()=>{
const words=Object.fromEntries(`mapHeading|Observation error map|观测误差地图
mapBack|Back to allocation map|返回分配地图
showMap|Show error map|查看误差地图
both|Both methods on identical sample|双方法 · 同一合格样本
noObs|Compare without observations (differences only)|不导入观测（仅数值差异）
pair|Paired method comparison|同样本方法对照
pairCount|paired targets|配对目标
pairAvailable|Available estimates|可用估计
pairCoverage|Coverage eligible|覆盖合格
pairIndividualExcluded|Individually excluded|单法排除
pairIndividual|Individually eligible|单法合格
pairUnpaired|Eligible but not paired|单法合格但未配对
pairExcluded|Excluded from paired metrics|未进入配对指标
pairBalance|Full-source balance|全源区守恒
pairAllocated|Allocated|已分配
pairResidual|Residual|未分配余量
pairConservation|Conservation error|守恒误差
pairDelta|Auxiliary minus uniform|辅助减普通
pairUniformErr|Uniform signed error|普通法偏差
pairAuxErr|Auxiliary signed error|辅助法偏差
numeric_only|Numeric contrast only|仅数值对照
model_missing|Model estimate missing|模型估计缺失
pairNoTruth|No observations: numerical differences only, not accuracy or uncertainty.|没有观测：只有数值差异，不是精度或不确定性。
pairTruth|Both error metrics use exactly the same covered, observed target IDs and relative-error denominators.|双法误差使用完全相同的已覆盖、含观测目标ID及相对误差分母。
pairLegend|Red = auxiliary higher / positive error · Blue = auxiliary lower / negative error · Grey = excluded|红 = 辅助更高 / 正偏差 · 蓝 = 辅助更低 / 负偏差 · 灰 = 排除
pairScale|Shared error scale|共用误差色标
pairRel|Mean abs. relative|平均绝对相对
pairModel|Model|模型
pairConfirm|I confirm the common ID, declared estimate unit, period, and model comparison. Without CSV this is a numeric comparison only.|我确认共同ID、估计单位、时段及模型对照。没有 CSV 时仅作数值比较。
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
 q("validationVariant").querySelector('[value="auxiliary"]').disabled=next.variant!=="auxiliary";q("validationVariant").querySelector('[value="both"]').disabled=next.variant!=="auxiliary";q("validationVariant").value=next.variant==="auxiliary"?"both":"uniform";q("validationNoObs").checked=false;
}
function mapMode(){const visible=!!current&&!busy&&mapActive&&!!provider?.();q("validationMapDock").hidden=!visible;document.body.classList.toggle("validation-map-active",visible);}
function noObs(){return q("validationVariant").value==="both"&&q("validationNoObs").checked;}
function sync(){
 if(!provider)return;let next=provider();bind(next);q("observationValidation").hidden=!next;
 document.querySelectorAll("[data-v]").forEach(el=>el.textContent=tr(el.dataset.v));mapMode();
 if(!next){q("validationResults").hidden=true;for(let id of ["validationRun","validationVerify","validationRestore","validationJSON","validationCSV","validationGeo"])q(id).disabled=true;return;}
 q("validationBinding").textContent=tr("bound")+" · "+next.sha.slice(0,12);
 q("validationFileName").textContent=observation?.name??tr("none");q("validationSavedName").textContent=saved?.name??tr("none");
 let both=q("validationVariant").value==="both";q("validationNoObsRow").hidden=!both;
 if(!both)q("validationNoObs").checked=false;
 let without=noObs();let obsFields=["validationFile","validationObsId","validationObsValue","validationObsUnit","validationObsDate","validationReference","validationRelationship"];
 for(let id of obsFields)q(id).closest("label").hidden=without;
 q("validationConfirm").nextElementSibling.textContent=tr(without?"pairConfirm":"confirm");
 let fields=without?inputs.filter(id=>!obsFields.includes(id)):inputs;
 let ready=(without||!!observation)&&fields.every(id=>q(id).value.trim())&&Number(q("validationCoverage").value)>0&&Number(q("validationCoverage").value)<=100&&q("validationConfirm").checked;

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
 let c={id_kind:id==="feature_id"?"feature_id":"property",target_id_field:id==="feature_id"?null:id.slice(9),observation_id_column:q("validationObsId").value.trim(),observation_value_column:q("validationObsValue").value.trim(),estimate_unit:q("validationEstimateUnit").value.trim(),observation_unit:q("validationObsUnit").value.trim(),estimate_date:q("validationEstimateDate").value.trim(),observation_date:q("validationObsDate").value.trim(),observation_reference:q("validationReference").value.trim(),relationship:q("validationRelationship").value,minimum_coverage:Number(q("validationCoverage").value)/100,variant:q("validationVariant").value,confirmed:q("validationConfirm").checked};
 if(noObs()){for(let k of ["observation_id_column","observation_value_column","observation_unit","observation_date","observation_reference"])c[k]="";c.relationship="not_provided";}return c;
}
async function run(reopen=false){
 let next=provider();if(!next||(!observation&&!noObs()))return;let local=++token,key=next.sha;busy=true;current=null;selected=null;phase="working";error="";sync();
 try{let request={mode:next.mode,payload:next.payload,expected_sha:key,observation_raw:noObs()?null:observation.raw,config:config()},res=await fetch(reopen?"/api/observation-validation-reopen":"/api/observation-validation",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(reopen?{request,evidence:saved.raw}:request)}),body=await res.json();
 if(local!==token||provider()?.sha!==key)return;if(!res.ok)throw Error(body.error||"Validation failed");current=body;mapActive=true;phase=reopen?"verified":"done";selected=body.result.rows.find(r=>r.status==="scored")?.target_key??body.result.rows.find(r=>r.status==="numeric_only")?.target_key??null;q("validationFilter").value=body.result.has_observations===false?"all":"scored";q("validationMapView").value=body.result.has_observations===false?"difference":"uniform_error";
 }catch(e){if(local===token){phase="blocked";error=e.message;current=null}}finally{if(local===token){busy=false;sync()}}
}
function restore(){try{let c=JSON.parse(saved.raw).config;if(!c)throw Error("Settings missing");q("validationNoObs").checked=c.relationship==="not_provided";let vals={validationTargetId:c.id_kind==="feature_id"?"feature_id":"property:"+c.target_id_field,validationVariant:c.variant,validationObsId:c.observation_id_column,validationObsValue:c.observation_value_column,validationEstimateUnit:c.estimate_unit,validationObsUnit:c.observation_unit,validationEstimateDate:c.estimate_date,validationObsDate:c.observation_date,validationReference:c.observation_reference,validationRelationship:c.relationship,validationCoverage:c.minimum_coverage*100};for(let [id,v] of Object.entries(vals))if(!q(id).readOnly)q(id).value=String(v??"");edit()}catch(e){invalidate();phase="blocked";error=e.message;sync()}}
function save(key,name,mime){if(!current||busy||provider()?.sha!==bound)return;let a=document.createElement("a"),uri=URL.createObjectURL(new Blob([current[key]],{type:mime}));a.href=uri;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(uri),2000)}
function tableHeader(keys){q("validationTableHead").replaceChildren(...keys.map(k=>{let th=document.createElement("th");th.textContent=tr(k);return th}));}
function tableLine(row,values){let line=document.createElement("tr");line.dataset.key=row.target_key;line.tabIndex=0;line.classList.toggle("selected",selected===row.target_key);for(let v of values){let td=document.createElement("td");td.textContent=v;td.title=String(v);line.append(td)}line.onclick=()=>{selected=row.target_key;render()};line.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selected=row.target_key;render()}};return line}
function render(){let r=current.result,m=r.metrics,c=r.counts;if(r.schema==="paired-allocation-observation-validation/1"){renderPair(r);return;}
 q("validationPairedMetrics").hidden=true;q("validationSingleMetrics").hidden=false;q("validationMapView").hidden=true;q("validationDockPair").hidden=true;q("validationDockTitle").textContent=tr("mapHeading");tableHeader(["id","estimate","observed","signed","relative","coverageShort","status"]);
 q("validationN").textContent=m.scored+" / "+c.targets+" "+tr("scoredCount");q("validationDockMetrics").textContent=m.scored+" / "+c.targets+" "+tr("scoredCount")+" · MAE "+fmt(m.mae)+" · RMSE "+fmt(m.rmse)+" · Bias "+fmt(m.bias)+" · "+tr("mare")+" "+pct(m.mean_absolute_relative_error);
 for(let [id,v] of Object.entries({validationMAE:fmt(m.mae),validationRMSE:fmt(m.rmse),validationBias:fmt(m.bias),validationMARE:pct(m.mean_absolute_relative_error)}))q(id).textContent=v;
 q("validationLimit").textContent=(r.config.relationship==="independent"?tr("declaredIndependent"):tr("notIndependent"))+(r.config.minimum_coverage<1?" "+tr("partial"):"");
 q("validationLegend").textContent=tr("nativeMap")+" · "+r.config.estimate_unit+" · "+tr("relativeZero")+": "+m.zero_observation_count;
 q("validationSkipped").textContent=[tr("no_source_support")+": "+c.no_source_support,tr("below_coverage")+": "+c.below_coverage,tr("missingAny")+": "+c.missing_observation_any,tr("notShown")].join(" · ");
 q("validationUnmatched").textContent=tr("unmatched")+": "+c.unmatched_observation+(c.unmatched_observation?" · "+r.unmatched_observations.slice(0,10).map(x=>x.stable_id).join(", "):"");
 q("validationHashes").textContent="Validation: "+r.sha256+"\nAllocation: "+r.allocation_sha256+"\nDownstream: "+r.downstream_sha256+"\nObservation CSV: "+r.observation_raw_sha256+"\nAnalysis CRS: "+r.area_crs;
 let filter=q("validationFilter").value,rows=[...r.rows].filter(x=>filter==="all"||(filter==="scored"?x.status==="scored":x.status!=="scored")).sort((a,b)=>(b.absolute_error??-1)-(a.absolute_error??-1)||a.target_key.localeCompare(b.target_key));
 q("validationRows").replaceChildren();for(let row of rows.slice(0,100)){let line=document.createElement("tr");line.dataset.key=row.target_key;line.tabIndex=0;line.classList.toggle("selected",selected===row.target_key);
 for(let v of [row.stable_id,fmt(row.estimate),fmt(row.observed),fmt(row.signed_error),pct(row.relative_absolute_error),pct(row.coverage_fraction),tr(row.status)]){let td=document.createElement("td");td.textContent=v;td.title=String(v);line.append(td)}line.onclick=()=>{selected=row.target_key;render()};line.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selected=row.target_key;render()}};q("validationRows").append(line)}
 let sel=r.rows.find(x=>x.target_key===selected);q("validationSelected").hidden=!sel;if(sel)q("validationSelected").textContent=sel.stable_id+" · "+tr(sel.status)+" · "+tr("estimate")+": "+fmt(sel.estimate)+" · "+tr("observed")+": "+fmt(sel.observed)+" · "+tr("signed")+": "+fmt(sel.signed_error);
 draw();
}
function renderPair(r){
 let m=r.metrics,c=r.counts,has=r.has_observations,view=q("validationMapView");
 q("validationSingleMetrics").hidden=true;q("validationPairedMetrics").hidden=false;view.hidden=false;
 for(let opt of view.options)opt.disabled=!has&&opt.value!=="difference";if(!has)view.value="difference";
 let title=has?c.scored+" / "+c.targets+" "+tr("pairCount"):c.numeric_only+" / "+c.targets+" "+tr("numeric_only");
 q("validationN").textContent=title;q("validationDockMetrics").textContent=title+(has?" · "+r.config.estimate_unit:" · "+tr("pairNoTruth"));q("validationDockTitle").textContent=tr(view.value==="difference"?"pairDelta":view.value==="uniform_error"?"pairUniformErr":"pairAuxErr");
 let panel=q("validationPairedMetrics"),strataExpanded=!!q("validationStrata")?.open;panel.replaceChildren();
 function comparisonTable(keys,rows){let wrap=document.createElement("div");wrap.className="tablewrap paired-table";let table=document.createElement("table"),head=document.createElement("thead"),trr=document.createElement("tr");for(let key of keys){let th=document.createElement("th");th.textContent=tr(key);trr.append(th)}head.append(trr);table.append(head);let body=document.createElement("tbody");for(let row of rows){let line=document.createElement("tr");for(let v of row){let cell=document.createElement("td");cell.textContent=v;line.append(cell)}body.append(line)}table.append(body);wrap.append(table);return wrap;}
 let variants=["uniform","auxiliary"],label=k=>tr(k==="uniform"?"uniform":"aux");
 q("validationDockPair").hidden=!has;q("validationDockPair").replaceChildren();
 if(has){let metricRows=variants.map(k=>[label(k),fmt(m[k].mae),fmt(m[k].rmse),fmt(m[k].bias),pct(m[k].mean_absolute_relative_error)]);panel.append(comparisonTable(["pairModel","mae","rmse","bias","pairRel"],metricRows));q("validationDockPair").append(comparisonTable(["pairModel","mae","rmse","bias","pairRel"],metricRows));}
    if(has){
    const detail=document.createElement("details");detail.id="validationStrata";detail.open=strataExpanded;detail.className="compact-method";let head=document.createElement("summary");head.textContent=document.documentElement.lang==="zh-CN"?"按已发布观测零值 / 正值分层":"Stratify by published zero / positive observations";detail.append(head);
    const scored=r.rows.filter(x=>x.status==="scored");
    let strata=[];for(const [group,subset] of [["zero",scored.filter(x=>x.observed===0)],["positive",scored.filter(x=>x.observed>0)]])for(const k of variants){
      let ms=subset.map(x=>x.models[k]),n=ms.length,rel=ms.filter(x=>x.relative_absolute_error!=null),mean=(a)=>a.length?a.reduce((t,v)=>t+v/a.length,0):null,scale=n?Math.max(...ms.map(x=>x.absolute_error)):0;
      strata.push({group,model:k,n,relative_n:rel.length,mae:mean(ms.map(x=>x.absolute_error)),rmse:n?(scale?scale*Math.sqrt(mean(ms.map(x=>(x.signed_error/scale)**2))):0):null,bias:mean(ms.map(x=>x.signed_error)),mare:mean(rel.map(x=>x.relative_absolute_error))});
    }
    const zh=document.documentElement.lang==="zh-CN";let wrap=document.createElement("div");wrap.className="tablewrap paired-table";let table=document.createElement("table"),thead=document.createElement("thead"),trr=document.createElement("tr");for(const v of [zh?"观测":"Observation",tr("pairModel"),"N",zh?"相对 N":"Relative N",tr("mae"),tr("rmse"),tr("bias"),tr("pairRel")]){let th=document.createElement("th");th.textContent=v;trr.append(th)}thead.append(trr);table.append(thead);let body=document.createElement("tbody");for(const z of strata){let row=document.createElement("tr");row.dataset.stratum=JSON.stringify(z);for(const v of [z.group==="zero"?(zh?"发布零":"Published zero"):(zh?"正值":"Positive"),label(z.model),z.n,z.relative_n,fmt(z.mae),fmt(z.rmse),fmt(z.bias),pct(z.mare)]){let td=document.createElement("td");td.textContent=v;row.append(td)}body.append(row)}table.append(body);wrap.append(table);detail.append(wrap);let hint=document.createElement("p");hint.className="muted";hint.textContent=zh?"仅同样本合格目标；相对误差不含零分母。由已封存逐行证据计算；发布零可能受保密扰动。":"Same paired scored targets only; zero denominators excluded from relative errors. Derived from sealed per-target rows; published zeros may be privacy-perturbed.";detail.append(hint);panel.append(detail);
   }
panel.append(comparisonTable(["pairModel","pairAvailable","pairCoverage","pairIndividual","pairIndividualExcluded","pairUnpaired"],variants.map(k=>[label(k),r.availability[k].estimate_available,r.availability[k].coverage_eligible,has?r.availability[k].individually_eligible:"—",has?c.targets-r.availability[k].individually_eligible:"—",has?r.availability[k].eligible_but_not_paired:"—"])));
 let balance=document.createElement("p");balance.className="flow-bound";balance.textContent=tr("pairBalance")+" · "+fmt(r.balance.source_total)+" "+r.config.estimate_unit;panel.append(balance,comparisonTable(["pairModel","pairAllocated","pairResidual","pairConservation"],variants.map(k=>[label(k),fmt(r.balance[k].allocated),fmt(r.balance[k].residual),r.balance[k].conservation_error.toExponential(2)])));
 q("validationLimit").textContent=has?tr("pairTruth")+" "+(r.config.relationship==="independent"?tr("declaredIndependent"):tr("notIndependent")):tr("pairNoTruth");
 q("validationSkipped").textContent=[tr("no_source_support")+": "+c.no_source_support,tr("below_coverage")+": "+c.below_coverage,tr("model_missing")+": "+c.model_missing,...(has?[tr("missingAny")+": "+c.missing_observation_any,tr("relativeZero")+": "+m.uniform.zero_observation_count]:[]),tr("notShown")].join(" · ");
 q("validationUnmatched").textContent=has?tr("unmatched")+": "+c.unmatched_observation+(c.unmatched_observation?" · "+r.unmatched_observations.slice(0,10).map(x=>x.stable_id).join(", "):""):"";
 q("validationHashes").textContent="Comparison: "+r.sha256+"\nAllocation: "+r.allocation_sha256+"\nUniform: "+r.uniform_baseline_sha256+"\nAuxiliary result: "+r.auxiliary_comparison_sha256+"\nPair sample: "+r.pair_sample_sha256+"\nSource: "+r.source_raw_sha256+"\nTarget: "+r.target_raw_sha256+"\nAuxiliary layer: "+r.ancillary_raw_sha256+"\nObservation: "+(r.observation_raw_sha256??"—")+"\nAnalysis CRS: "+r.area_crs;
 let keys=["id","uniform","aux","pairDelta",...(has?["observed","pairUniformErr","pairAuxErr","relative"]:[]),"coverageShort","status"];tableHeader(keys);
 let filter=q("validationFilter").value,value=row=>view.value==="uniform_error"?row.models.uniform.signed_error:view.value==="auxiliary_error"?row.models.auxiliary.signed_error:row.difference;
 let rows=[...r.rows].filter(x=>filter==="all"||(filter==="scored"?x.status==="scored":x.status!=="scored")).sort((a,b)=>Math.abs(value(b)??0)-Math.abs(value(a)??0)||a.target_key.localeCompare(b.target_key));
 q("validationRows").replaceChildren(...rows.slice(0,100).map(row=>tableLine(row,[row.stable_id,fmt(row.models.uniform.estimate),fmt(row.models.auxiliary.estimate),fmt(row.difference),...(has?[fmt(row.observed),fmt(row.models.uniform.signed_error),fmt(row.models.auxiliary.signed_error),pct(row.models.uniform.relative_absolute_error)+" / "+pct(row.models.auxiliary.relative_absolute_error)]:[]),pct(row.coverage_fraction),tr(row.status)])));
 let sel=r.rows.find(x=>x.target_key===selected);q("validationSelected").hidden=!sel;if(sel)q("validationSelected").textContent=sel.stable_id+" · "+tr(sel.status)+" · "+tr("uniform")+": "+fmt(sel.models.uniform.estimate)+" · "+tr("aux")+": "+fmt(sel.models.auxiliary.estimate)+" · "+tr("pairDelta")+": "+fmt(sel.difference)+(has?" · "+tr("observed")+": "+fmt(sel.observed)+" · "+tr("pairUniformErr")+": "+fmt(sel.models.uniform.signed_error)+" · "+tr("pairAuxErr")+": "+fmt(sel.models.auxiliary.signed_error):"");
 draw();
}
let paths=[];
function polys(g){return g.type==="Polygon"?[g.coordinates]:g.coordinates}
function draw(){let r=current.result,can=q("validationMap"),ctx=can.getContext("2d"),b=[Infinity,Infinity,-Infinity,-Infinity];
 for(let row of r.rows)for(let poly of polys(row.geometry))for(let ring of poly)for(let [x,y] of ring)b=[Math.min(b[0],x),Math.min(b[1],y),Math.max(b[2],x),Math.max(b[3],y)];
 let s=Math.min((can.width-60)/Math.max(b[2]-b[0],1e-12),(can.height-60)/Math.max(b[3]-b[1],1e-12)),px=x=>(x-(b[0]+b[2])/2)*s+can.width/2,py=y=>(-y+(b[1]+b[3])/2)*s+can.height/2;
 ctx.fillStyle="#edf5f5";ctx.fillRect(0,0,can.width,can.height);
 let paired=r.schema==="paired-allocation-observation-validation/1",mode=q("validationMapView").value;
 function display(row){if(!paired)return row.signed_error;if(mode==="difference")return row.difference;if(mode==="uniform_error")return row.models.uniform.signed_error;return row.models.auxiliary.signed_error;}
 let max=paired?(mode==="difference"?Math.max(0,...r.rows.map(x=>Math.abs(x.difference??0))):Math.max(0,...r.rows.flatMap(x=>[x.models.uniform.absolute_error??0,x.models.auxiliary.absolute_error??0]))):Math.max(0,...r.rows.map(x=>x.absolute_error??0));paths=[];
 if(paired)q("validationLegend").textContent=tr("pairLegend")+" · "+tr(mode==="difference"?"pairDelta":"pairScale")+": ±"+fmt(max)+" "+r.config.estimate_unit+" · WGS84";

 for(let row of r.rows){let path=new Path2D();for(let poly of polys(row.geometry))for(let ring of poly){ring.forEach(([x,y],i)=>i?path.lineTo(px(x),py(y)):path.moveTo(px(x),py(y)));path.closePath()}
 let val=display(row),eligible=paired&&mode==="difference"?val!=null&&row.coverage_pass:row.status==="scored"&&val!=null,ratio=max&&val!=null?Math.abs(val)/max:0,color=!eligible?"#cbd5da":val>0?"rgba(184,62,54,"+(.20+.75*ratio)+")":val<0?"rgba(39,102,173,"+(.20+.75*ratio)+")":"#edf6f1";
 ctx.fillStyle=color;ctx.fill(path,"evenodd");ctx.strokeStyle=row.target_key===selected?"#172b3b":"#78929c";ctx.lineWidth=row.target_key===selected?3:1.2;ctx.stroke(path);paths.push({path,key:row.target_key})}
}
function mount(get){provider=get;
 let dock=document.createElement("section");dock.id="validationMapDock";dock.className="validation-dock";dock.hidden=true;
 dock.innerHTML='<div class="topline"><h2 id="validationDockTitle" data-v="mapHeading"></h2><select id="validationMapView" hidden aria-label="Map comparison view"><option value="difference" data-v="pairDelta"></option><option value="uniform_error" data-v="pairUniformErr"></option><option value="auxiliary_error" data-v="pairAuxErr"></option></select><button id="validationMapBack" type="button" data-v="mapBack"></button></div><p id="validationDockMetrics" class="flow-bound"></p><div id="validationDockPair" hidden></div>';
 document.querySelector(".map-panel").prepend(dock);dock.append(q("validationMap").parentElement,q("validationLegend"),q("validationSelected"));
 let show=document.createElement("button");show.id="validationShowMap";show.type="button";show.dataset.v="showMap";q("validationResults").insertBefore(show,q("validationResults").firstChild);
 q("validationMapBack").onclick=()=>{mapActive=false;sync()};show.onclick=()=>{mapActive=true;sync();dock.scrollIntoView({block:"start"})};
for(let id of inputs)q(id).addEventListener("input",edit);q("validationNoObs").addEventListener("change",edit);q("validationMapView").onchange=()=>{if(current)render()};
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
