"use strict";
(()=>{
const q=id=>document.getElementById(id);
let lang="en";try{lang=localStorage.getItem("gis-copilot-language")==="zh-CN"?"zh-CN":"en"}catch(_){}
const W={
grid:["Multiscale research","多尺度科研"],language:["Language","语言"],eyebrow:["RESEARCH WORKFLOW · METHOD EVIDENCE","科研工作流 · 方法证据"],title:["Compare precomputed scenarios","预计算情景对照"],intro:["Compare 3–6 estimates on one declared support roster. An optional reference adds a separate complete-case error comparison; it does not prove independence.","在同一声明的空间单元上比较 3–6 组估计。可选参考数据用于独立的完整样本误差对照，不自动证明独立性。"],
input:["1 · Scenario table","1 · 情景数据表"],scenarioFile:["CSV: stable IDs and estimate columns","CSV：稳定 ID 和情景估计列"],fileHint:["UTF-8 comma CSV, maximum 2,000 IDs. One row per ID; numeric nonnegative values; blank = missing.","UTF-8 逗号 CSV，最多 2,000 个 ID。每个 ID 一行，非负数值，空白为缺失。"],id:["Stable ID column","稳定 ID 列"],variants:["Choose 3–6 scenario columns","选择 3–6 个情景列"],baseline:["Baseline column","对照基线列"],
declarations:["2 · Comparable definitions","2 · 可比定义"],quantity:["Quantity / statistic","变量 / 统计量"],unit:["Unit","单位"],period:["Reference period","参考时期"],semantics:["Value semantics","数据含义"],choose:["Choose…","请选择…"],additive:["Additive total","可加总量"],intensive:["Intensive / rate","强度 / 比率"],support:["Spatial support / ID definition","空间支持与 ID 定义"],source:["Scenario provenance and method definitions","情景来源与方法说明"],reference:["3 · Optional reference validation","3 · 可选参考数据验证"],refHint:["Reference IDs may be absent from the model roster. Only all-model numeric IDs with numeric reference score; a reference is not automatically independent.","参考 ID 可与模型范围不同。所有情景和参考值都有效的共同 ID 才计算误差；参考不自动等同独立验证。"],refFile:["Reference CSV","参考 CSV"],refValue:["Reference value column","参考值列"],clear:["Clear reference","清除参考"],copy:["Copy candidate definitions (review)","复制情景定义（须复核）"],refSource:["Reference provenance and sample limitations","参考数据来源与样本局限"],relationship:["Reference relationship","参考数据关系"],independent:["Independent · declared","独立 · 用户声明"],same:["Same-source comparison","同源对照"],unknown:["Independence unknown","独立性未知"],refConfirm:["I checked reference quantity, period, units, support and relationship.","已核对参考指标、时间、单位、空间支持和关系。"],confirm:["I verified comparable quantities and statistics, common IDs and provenance; no model is fitted here.","已核对可比变量及统计量、共同 ID 与来源；本工具不拟合模型。"],run:["Compare current scenarios","比较当前情景"],
restore:["Restore and verify saved evidence","恢复并验证已有证据"],restoreHint:["Load exact original CSV files first, then saved JSON; restore definitions, re-confirm and recompute.","先加载原始 CSV，再加载已保存 JSON；恢复定义，重新确认并计算核验。"],restoreSettings:["Restore definitions","恢复定义"],verify:["Recompute and verify","重新计算并核验"],empty:["Ready for a research comparison","准备科研对照"],emptyHint:["Select a scenario table and baseline. All comparisons use the same complete IDs; absent values never become zero.","选择情景表和基线。所有比较使用相同完整 ID；缺失不替代为零。"],
summary:["4 · Common-sample results","4 · 共同样本结果"],diagnostic:["Review ID-level differences","复核 ID 级差异"],sort:["Inspect","查看"],spread:["Largest scenario spread","最大情景差异"],maxError:["Largest reference error","最大参考误差"],missing:["Excluded / incomplete IDs","排除 / 不完整 ID"],deliver:["5 · Reproducible evidence","5 · 可复现证据"],deliverHint:["Save JSON for rebind and a full row CSV. CSV columns map to the ordered scenario names in JSON; visual values are rounded.","保存 JSON 供重新绑定，并导出完整逐行 CSV。CSV 列按 JSON 内情景顺序映射；界面显示为舍入值。"],json:["Download evidence JSON","下载证据 JSON"],csv:["Download all rows CSV","下载完整逐行 CSV"],limits:["Method and interpretation limits","方法及解释边界"],roster:["Roster IDs","样本 ID"],common:["Common scenario IDs","共同情景 ID"],scored:["Reference-scored IDs","参考计分 ID"],excluded:["Incomplete IDs","情景缺失 ID"],model:["Scenario","情景"],available:["Available n","有效 N"],mean:["Common mean","共同均值"],total:["Common total","共同总量"],delta:["Mean delta","平均差"],absDelta:["Mean absolute delta","平均绝对差"],bias:["Bias","偏差"],relative:["MARE (nonzero)","MARE（非零）"],mae:["MAE","MAE"],rmse:["RMSE","RMSE"],observation:["Reference","参考值"],status:["Status","状态"],noRef:["No reference · differences only","无参考 · 仅差异"],scope:["Common complete IDs only; reference metrics use the same further numeric subset for every model. No automatic winning scenario.","仅比较完整共同 ID；误差指标对所有情景使用同一进一步有效参考子集，不自动判定优胜情景。"],noCommon:["No common numeric IDs; no scenario statistics are computed.","无共同有效 ID，不计算情景统计。"],refNone:["No numeric reference matches on the common sample.","共同样本中没有有效参考匹配。"],refOutside:["Reference IDs outside roster","参考范围外 ID"],relativeN:["Relative denominator (reference > 0)","相对误差样本数（参考 > 0）"],ready:["Ready; confirm declarations.","准备就绪；请确认声明。"],loading:["Reading file…","正在读取文件…"],loaded:["Loaded","已加载"],blocked:["Blocked: ","已阻止："],running:["Computing locally…","本地计算中…"],done:["Computed.","计算完成。"],verified:["Saved evidence recomputed and matched.","已重算并匹配保存证据。"],stale:["Inputs changed. Recompute.","输入已变化，请重新计算。"],restored:["Definitions restored; re-confirm before recompute.","已恢复定义，重新确认后计算。"],baselineTag:[" (baseline)","（基线）"],reference_id_absent:["Reference ID absent","参考 ID 缺失"],reference_value_missing:["Reference value missing","参考值缺失"],incomplete_scenarios:["Incomplete scenarios","情景值不完整"],scenario_only:["Scenario only","仅情景"],scoredState:["Scored","已计分"],chartMetric:["Chart metric","图表指标"],idLabel:["Stable ID","稳定 ID"],spreadLabel:["Scenario spread","情景极差"],metricHint:["A signed mean delta can cancel out. Compare absolute differences and reference metrics separately; display is rounded.","平均带符号差值可能相互抵消，应分别查看绝对差与参考误差；显示为舍入值。"]
};
Object.assign(W,{pairedAbs:["Paired absolute-error change","配对绝对误差变化"],pairedRelative:["Paired relative-error change","配对相对误差变化"],signedDelta:["Signed scenario difference","情景有符号差值"],subset:["Reference subset","参考值子集"],allScored:["All scored IDs","全部已评分 ID"],zeroRef:["Zero reference","零参考值"],positiveRef:["Positive reference","正参考值"]});
const LIMIT_ZH=[
"仅对预计算的情景估计做对照；不拟合也不复现估算器。",
"情景均值、总量及基线对照只使用完整共同 ID；误差还要求所有情景和参考都有数值。",
"ID 对齐不认证几何、空间支持、来源、样本代表性或独立性；包括所比较统计量在内的这些定义均由使用者声明。",
"只在共同有效参考样本计算误差；零参考值不进入相对误差分母，缺失不是零。",
"只有声明可加总的数据才汇总共同范围；强度不求和，均值为等 ID 权重。",
"情景差值和极差不是置信区间；不自动判定哪个情景最正确。"
];
const t=k=>W[k]?.[lang==="zh-CN"?1:0]??k;
let raw=null,refRaw=null,headers=[],refHeaders=[],saved=null,current=null,epoch=0,busy=false,phase="ready",error="",sourceError=false,refError=false,pending=new Set();
let readGeneration={scenario:0,ref:0,saved:0};
function fmt(v){return v==null?"—":new Intl.NumberFormat(lang==="zh-CN"?"zh-CN":"en",{maximumFractionDigits:4}).format(Math.abs(v)<0.00005?0:v)}
function setStatus(id,msg,bad=false){let e=q(id);e.textContent=msg;e.classList.toggle("error",bad)}
function clearResult(){window.ResearchTable.setResultFocus(false);epoch++;current=null;busy=false;q("results").hidden=true;q("empty").hidden=false;q("evidence").disabled=q("csv").disabled=true}
function dirty(uncheck=true){if(current||busy)phase="stale";clearResult();if(uncheck){q("confirm").checked=false;q("refConfirm").checked=false}error="";sync()}
function selected(){return Array.from(q("variants").querySelectorAll('input:checked')).map(e=>e.value)}
function options(el,values,wanted){el.replaceChildren(new Option(t("choose"),""),...values.map(v=>new Option(v,v)));el.value=values.includes(wanted)?wanted:""}
function updateBaseline(wanted=q("baseline").value){options(q("baseline"),selected(),wanted)}
function buildVariants(chosen=[]){let id=q("idColumn").value,host=q("variants");host.replaceChildren();
 for(const h of headers.filter(v=>v!==id)){let label=document.createElement("label"),ch=document.createElement("input"),text=document.createElement("span");ch.type="checkbox";ch.value=h;ch.checked=chosen.includes(h);text.textContent=h;label.append(ch,text);host.append(label);ch.onchange=()=>{updateBaseline();dirty()}}
 updateBaseline();
}
const parseHeader=ResearchTable.parseHeader;
async function load(kind,file){let token=++readGeneration[kind],isRef=kind==="ref",status=isRef?"refStatus":"fileStatus";pending.add(kind);if(isRef){refRaw=null;refHeaders=[];refError=!!file}else{raw=null;headers=[];sourceError=!!file}dirty();setStatus(status,file?t("loading"):"");try{
 if(!file)return;if(file.size>4*1024*1024)throw Error("CSV exceeds 4 MiB");
 let text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());let fields=parseHeader(text);if(fields.length<(isRef?2:4))throw Error("Not enough columns");
 if(token!==readGeneration[kind])return;
 if(isRef){refRaw=text;refHeaders=fields;refError=false;options(q("refID"),fields,fields[0]);options(q("refValue"),fields,fields[1])}
 else{raw=text;headers=fields;sourceError=false;options(q("idColumn"),fields,fields[0]);buildVariants()}
 setStatus(status,t("loaded")+": "+file.name);
 }catch(e){if(token===readGeneration[kind])setStatus(status,t("blocked")+e.message,true)}finally{if(token===readGeneration[kind]){pending.delete(kind);sync()}}}
function refConfig(){return refRaw===null?null:{id_column:q("refID").value,value_column:q("refValue").value,quantity:q("refQuantity").value.trim(),unit:q("refUnit").value.trim(),period:q("refPeriod").value.trim(),support:q("refSupport").value.trim(),semantics:q("refSemantics").value,source:q("refSource").value.trim(),relationship:q("relationship").value,confirmed:q("refConfirm").checked}}
function config(){return {id_column:q("idColumn").value,columns:selected(),baseline:q("baseline").value,quantity:q("quantity").value.trim(),unit:q("unit").value.trim(),period:q("period").value.trim(),support:q("support").value.trim(),semantics:q("semantics").value,source:q("source").value.trim(),confirmed:q("confirm").checked,reference:refConfig()}}
function ready(){const c=config();return !!raw&&!sourceError&&!refError&&!pending.size&&c.columns.length>=3&&c.columns.length<=6&&!!c.baseline&&!!c.id_column&&[c.quantity,c.unit,c.period,c.support,c.semantics,c.source].every(Boolean)&&c.confirmed&&(!c.reference||Object.values(c.reference).every(Boolean))}
function sync(){q("run").disabled=busy||!ready();q("verify").disabled=busy||!saved||!ready();q("restore").disabled=busy||!saved||!raw||pending.size>0;q("status").classList.toggle("error",phase==="blocked");q("status").textContent=t(phase)+(error?" "+error:"");q("evidence").disabled=q("csv").disabled=!current||busy}
function localize(){document.documentElement.lang=lang;q("lang").value=lang;try{localStorage.setItem("gis-copilot-language",lang)}catch(_){};document.querySelectorAll("[data-s]").forEach(e=>e.textContent=t(e.dataset.s));for(const id of ["idColumn","baseline","refID","refValue"])if(q(id).options[0]?.value==="")q(id).options[0].textContent=t("choose");sync();if(current)render()}
q("lang").onchange=()=>{lang=q("lang").value;localize()};
q("scenarioFile").onchange=()=>load("scenario",q("scenarioFile").files[0]);
q("refFile").onchange=()=>load("ref",q("refFile").files[0]);
q("clearRef").onclick=()=>{q("refFile").value="";load("ref",null)};
q("copyRef").onclick=()=>{for(const [a,b] of [["quantity","refQuantity"],["unit","refUnit"],["period","refPeriod"],["support","refSupport"],["semantics","refSemantics"]])q(b).value=q(a).value;dirty()};
q("idColumn").onchange=()=>{buildVariants(selected());dirty()};q("baseline").onchange=()=>dirty();
for(const id of ["quantity","unit","period","support","semantics","source","refID","refValue","refQuantity","refUnit","refPeriod","refSupport","refSemantics","refSource","relationship"])q(id).oninput=q(id).onchange=()=>dirty();
for(const id of ["confirm","refConfirm"])q(id).onchange=()=>dirty(false);
q("savedFile").onchange=async()=>{let token=++readGeneration.saved;saved=null;sync();try{let f=q("savedFile").files[0];if(!f)return;if(f.size>20*1024*1024)throw Error("Evidence exceeds 20 MiB");let text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer());let doc=JSON.parse(text);if(doc.schema!=="research-scenario-comparison/1"||!doc.config||typeof doc.sha256!=="string")throw Error("Saved evidence schema invalid");if(token!==readGeneration.saved)return;saved={text,doc};setStatus("savedStatus",t("loaded")+": "+f.name)}catch(e){if(token===readGeneration.saved)setStatus("savedStatus",t("blocked")+e.message,true)}finally{if(token===readGeneration.saved)sync()}};
q("restore").onclick=()=>{if(!saved)return;try{let c=saved.doc.config;
 if(!headers.includes(c.id_column)||!Array.isArray(c.columns)||!c.columns.every(v=>headers.includes(v))||c.reference&&!refRaw||!c.reference&&refRaw)throw Error("Original scenario/reference columns or file presence differ");
 q("idColumn").value=c.id_column;buildVariants(c.columns);updateBaseline(c.baseline);
 for(const id of ["quantity","unit","period","support","semantics","source"])q(id).value=c[id];
 if(c.reference){let r=c.reference;if(!refHeaders.includes(r.id_column)||!refHeaders.includes(r.value_column))throw Error("Original reference columns differ");q("refPanel").open=true;for(const [id,k] of [["refID","id_column"],["refValue","value_column"],["refQuantity","quantity"],["refUnit","unit"],["refPeriod","period"],["refSupport","support"],["refSemantics","semantics"],["refSource","source"],["relationship","relationship"]])q(id).value=r[k]}
 dirty();setStatus("savedStatus",t("restored"))}catch(e){dirty();setStatus("savedStatus",t("blocked")+e.message,true)}};
async function run(reopen){if(busy||!ready()||reopen&&!saved)return;clearResult();let token=epoch;busy=true;phase="running";error="";sync();try{let payload={raw,config:config(),reference_raw:refRaw};if(reopen)payload.evidence=saved.text;let response=await fetch("/api/scenario-comparison"+(reopen?"-reopen":""),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}),data=await response.json();if(token!==epoch)return;if(!response.ok)throw Error(data.error||"Request rejected");current=data;q("chartMetric").value=data.result.config.reference?"pairedAbs":"signedDelta";q("pairedSubset").value="all";phase=reopen?"verified":"done";render();q("results").scrollIntoView({block:"start"})}catch(e){if(token===epoch){phase="blocked";error=e.message;current=null}}finally{if(token===epoch){busy=false;sync()}}}
q("run").onclick=()=>run(false);q("verify").onclick=()=>run(true);
function node(tag,text){let e=document.createElement(tag);e.textContent=text;return e}
function table(id,heads,rows){let tab=q(id),h=document.createElement("thead"),tr=document.createElement("tr");for(const v of heads)tr.append(node("th",v));h.append(tr);let b=document.createElement("tbody");for(const row of rows){let r=document.createElement("tr");for(const v of row)r.append(node("td",v));b.append(r)}tab.replaceChildren(h,b)}
function renderRows(){if(!current)return;let r=current.result,sort=q("sort").value,rows=[...r.rows];
 if(sort==="missing")rows=rows.filter(v=>v.status!=="scored"&&v.status!=="scenario_only");
 else if(sort==="error")rows.sort((a,b)=>Math.max(-1,...b.errors.filter(Boolean).map(e=>e.absolute_error))-Math.max(-1,...a.errors.filter(Boolean).map(e=>e.absolute_error)));
 else rows.sort((a,b)=>(b.spread??-1)-(a.spread??-1));
 const hs=[t("idLabel"),t("status"),...r.config.columns,t("spreadLabel"),...(r.config.reference?[t("observation"),t("maxError")]:[])];
 table("rows",hs,rows.slice(0,30).map(v=>[v.stable_id,t(v.status==="scored"?"scoredState":v.status),...v.values.map(fmt),fmt(v.spread),...(r.config.reference?[fmt(v.observation),fmt(v.errors.some(Boolean)?Math.max(...v.errors.filter(Boolean).map(e=>e.absolute_error)):null)]:[])]));
 q("rowStatus").textContent=Math.min(rows.length,30)+" / "+rows.length+" · "+t("deliverHint");
}
function render(){if(!current)return;const r=current.result,s=r.sample,ref=r.config.reference;
 q("results").hidden=false;q("empty").hidden=true;window.ResearchTable.setResultFocus(true);q("refBadge").textContent=ref?t(ref.relationship==="same_source"?"same":ref.relationship):t("noRef");
 q("stats").replaceChildren(...[[t("roster"),s.roster_n],[t("common"),s.common_n],[t("scored"),s.reference_scored_n],[t("excluded"),s.roster_n-s.common_n]].map(([k,v])=>{let e=document.createElement("div");e.className="stat";e.append(node("span",k),node("strong",fmt(v)));return e}));
 q("scopeNotice").textContent=(lang==="zh-CN"?"仅共同有效样本；缺失不替零。":"Common complete sample only; missing ≠ zero.")+(ref?(ref.relationship==="same_source"?(lang==="zh-CN"?" 同源，非独立验证。":" Same-source, not independent validation."):(lang==="zh-CN"?" 独立性为声明，未经认证。":" Independence is declared, not authenticated."))+" · "+t("relativeN")+": "+(r.models[0].reference_metrics?.relative_count??0)+" · "+t("refOutside")+": "+s.reference_outside_roster_ids.length:(lang==="zh-CN"?" 无参考，差异不等于准确度。":" No reference; difference is not accuracy."))+(s.common_n===0?" "+t("noCommon"):ref&&s.reference_scored_n===0?" "+t("refNone"):"");
 const metric=q("chartMetric");for(const option of metric.options)option.disabled=!ref&&!["absDelta","signedDelta"].includes(option.value);
 if(metric.selectedOptions[0]?.disabled||!metric.value)metric.value=ref?"pairedAbs":"signedDelta";
 renderChart();
 table("modelTable",[t("model"),t("available"),t("mean"),...(r.config.semantics==="additive_total"?[t("total")]:[]),t("delta"),t("absDelta"),...(ref?[t("mae"),t("rmse"),t("bias"),t("relative")]:[])],r.models.map(m=>[m.column+(m.column===r.config.baseline?t("baselineTag"):""),fmt(m.available_n),fmt(m.mean),...(r.config.semantics==="additive_total"?[fmt(m.common_total)]:[]),fmt(m.mean_delta),fmt(m.mean_absolute_delta),...(ref?[fmt(m.reference_metrics.mae),fmt(m.reference_metrics.rmse),fmt(m.reference_metrics.bias),fmt(m.reference_metrics.mean_absolute_relative_error==null?null:100*m.reference_metrics.mean_absolute_relative_error)+(m.reference_metrics.mean_absolute_relative_error==null?"":"%")]:[])]));
 q("metricsHint").textContent=t("metricHint");q("limits").hidden=false;
 q("limitations").replaceChildren(...r.limitations.map((x,i)=>node("li",lang!=="zh-CN"?x:LIMIT_ZH[i]??(!ref?"未提供外部参考；情景差异不是准确度。":ref.relationship==="independent"?"独立性由用户声明，本工具不自行认证。":"同源参考或独立性未知；误差不构成独立验证。"))));q("fingerprint").textContent=r.sha256;
 q("sort").querySelector('option[value="error"]').disabled=!ref;if(!ref&&q("sort").value==="error")q("sort").value="spread";renderRows();
}
function renderChart(){if(!current)return;let r=current.result,key=q("chartMetric").value,relative=key==="relative";
 const isPaired=["pairedAbs","pairedRelative","signedDelta"].includes(key);
 q("pairedSubsetRow").hidden=key!=="pairedAbs";
 if(isPaired){q("chartTitle").textContent=t(key);window.ResearchVisuals.renderPaired(q("bars"),r,r.config.columns,lang,key,q("pairedSubset").value);return}
 delete q("bars").dataset.sampleN;
 const val=m=>key==="absDelta"?m.mean_absolute_delta:relative?(m.reference_metrics?.mean_absolute_relative_error==null?null:100*m.reference_metrics.mean_absolute_relative_error):m.reference_metrics?.[key],maximum=Math.max(0,...r.models.map(m=>val(m)??0));
 const display=v=>fmt(v)+(relative&&v!=null?"%":"");q("chartTitle").textContent=t(key);
 q("bars").replaceChildren(...r.models.map(m=>{let row=document.createElement("div");row.className="bar-row";let title=node("span",m.column+(m.column===r.config.baseline?t("baselineTag"):"")),bar=document.createElement("progress");bar.max=maximum||1;bar.value=val(m)??0;bar.setAttribute("aria-label",m.column+" "+display(val(m)));row.append(title,bar,node("span",display(val(m))));return row}));
}
q("chartMetric").onchange=renderChart;q("pairedSubset").onchange=renderChart;
q("sort").onchange=renderRows;
function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
q("evidence").onclick=()=>{if(current&&!busy)download(current.evidence_json,"scenario-evidence.json","application/json")};
q("csv").onclick=()=>{if(current&&!busy)download(current.csv,"scenario-comparison.csv","text/csv")};
localize();
})();
