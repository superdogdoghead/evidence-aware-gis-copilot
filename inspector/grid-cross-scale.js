"use strict";
(()=>{
const q=id=>document.getElementById(id);
const crossGuided=new URLSearchParams(location.search).get("cross-scale")==="1";
const words=Object.fromEntries(`open|Cross-scale publication check →|粗细尺度发布值核对 →
title|Cross-scale reconciliation|粗细尺度发布核对
close|Close|收起
notice|Published sums are not independent truth. Missing cells are not zero and publication discrepancies are not model errors.|发布值并非独立真值；缺格不等于零，粗细发布差额不是模型误差。
coarse|Aligned coarse grid definition|粗格网对齐定义
size|Coarse side (m)|粗格边长（米）
position|Coordinate convention|坐标约定
center|Centre|中心
corner|Lower left|左下角
ox|Coarse origin E|粗格原点 E
oy|Coarse origin N|粗格原点 N
coarseReference|Coarse grid metadata source|粗格规范来源
fineCrs|Same native CRS|相同原生 CRS
indicator|Identical indicator|相同统计指标
unit|Value unit|数值单位
date|Same reference date|相同统计日期
ref|Publication source and comparability|发布来源与可比性说明
coarseCSV|Optional official coarse CSV|可选官方粗格 CSV
encoding|Encoding|编码
delimiter|Delimiter|分隔符
decimal|Decimal|小数点
id|Stable ID field|稳定 ID 字段
value|Numeric field|数值字段
missing|Missing codes (JSON array)|缺失标记（JSON 数组）
zero|Published-zero codes (JSON array)|发布零值标记（JSON 数组）
preset|Fill Zensus 1km mapping; verify|填入 Zensus 1km 映射，需核对
pairUpload|Optional paired observation evidence|可选双方法观测证据
pairEvidence|Saved paired JSON|已保存双方法 JSON
target|Original published fine target GeoJSON|原始细格目标 GeoJSON
pairLimit|Original native target geometry and ID must match checked fine support. Imported evidence is checked, not a rerun of its allocation.|原目标 ID 与原生几何必须匹配已核细格；核对导入证据，不重算原分配。
confirm|I verified complete aligned coarse scope, metadata, units, date and identical indicator; absent rows are not zero.|已核对完整粗格范围、规范、单位、日期和相同统计指标；缺行不等于零。
run|Reconcile publications|核对发布值
reopen|Reopen saved reconciliation|重开已保存核对
verify|Recompute and verify|重新计算并核验
map|Publication / paired error map|发布状态 / 双方法误差图
publication|Publication state|发布状态
uniform|Uniform error|普通法误差
auxiliary|Auxiliary error|辅助法误差
json|Evidence JSON|证据 JSON
csv|Coarse summary CSV|粗格汇总 CSV
expected|Expected fine cells|应有细格
published|Published numeric|发布数值
unpublished|Unpublished|未发布
reported_missing|Reported missing|报告缺失
zeroCount|Published zero|发布零
positive|Positive|正值
fineTotal|Fine published sum|细格发布合计
coarseTotal|Coarse published sum|粗格发布合计
delta|Comparable difference|可比格差额
group|Coarse group|粗格
coarseState|Coarse publication|粗格发布状态
model|Method|方法
n|Paired n|配对 N
relN|Relative n|相对 N
mae|MAE|MAE
rmse|RMSE|RMSE
bias|Bias|Bias
mare|MARE|平均绝对相对误差
excluded|Excluded published targets|未计入误差的发布格
all|Full sample|全集
ready|Confirm definitions and run.|确认定义后运行。
busy|Checking originals and evidence…|正在核对原文件与证据…
done|Reconciled.|核对完成。
verified|Saved reconciliation recomputed and matched.|重算与已保存证据一致。
stale|Inputs changed. Run again.|输入已变化，请重新运行。
blocked|Blocked: |已阻止：
not_provided|Not provided|未提供
not_in_uploaded_coarse_csv|Absent from uploaded coarse CSV|上传粗格 CSV 无该行
published_value|Published value|发布数值
published_zero_code|Published zero code|发布零标记
no_pair_target|No paired target|无配对目标
missing_observation|Missing observation|缺少观测
no_source_support|No source support|无源支撑
below_coverage|Below coverage|覆盖不足
model_missing|Model missing|模型缺失
scored|Scored|已评分
noPair|Import paired evidence and original targets to stratify errors.|导入已保存双方法证据与原始目标后可分层分析。
legendPub|Green = positive, pale = published zero; grey hatch = unpublished, orange hatch = reported missing; outlines = coarse support.|深绿=正值，浅绿=发布零；灰色斜线=未发布，橙色斜线=报告缺失；深蓝边框=粗格。
legendErr|Red = overestimate, blue = underestimate, shared scale; grey solid = unscored published, hatch = unpublished/missing (not scored).|红=高估、蓝=低估，共用色标；实心灰=未评分发布格，斜线=未发布/缺失（不评分）。
pairSeal|Imported pair seal checked; allocation not re-executed.|导入配对证据已核验封存指纹；未重算原分配。
click|Click a coarse outline or row to highlight its scope.|点击粗格或表行可高亮其范围。
filePending|Reading file…|正在读取文件…
fileRejected|Unable to read selected file. Replace it or explicitly clear it.|选中文件读取失败。请更换有效文件或明确清除。
fileLimit|File exceeds permitted size. Crop CSV first where applicable.|文件超过大小限制；CSV 请先按范围裁剪。
clearFile|Clear selected file|清除已选文件
connectedTitle|Connected same-source experiment|直接运行同源受控实验
connectedEnable|Build controlled coarse totals and validate using checked published fine cells|由已核细格构建受控粗总量并验证
connectedLimit|Coarse model totals come from published fine sums on their union only. Official coarse totals are for reconciliation, never model input. This tests spatial redistribution, not independent accuracy or unknown cells.|模型粗总量取已发布细格合计及其几何并集，官方粗格只对账、不入模型。仅检验空间重分配；不是独立精度或未知细格预测。
weightRaster|Native GeoTIFF weighting layer|原生 GeoTIFF 权重层
band|Band|波段
weightMode|Weight semantics|权重含义
density|Nonnegative density|非负密度
pixelTotal|Nonnegative pixel total|非负像元总量
weightUnit|Weight unit / index|权重单位 / 指数
weightReference|Weight source, date and limitations|权重来源、日期、限制
weightConfirm|I confirm weight semantics, original source, no fine-observation fitting or tuning.|我确认权重含义、原始来源，未用细格观测拟合或调参。
connectedRun|Run controlled experiment + reconcile|运行受控实验并核对
connectedSeal|Original CSV and TIFF allocation and comparison recomputed. Same-source, not independent validation.|已从原 CSV 与 TIFF 重算分配及对照；同源，非独立验证。
derivedArtifacts|Recomputed audit artifacts|重算证据及派生文件
derivedLimit|Generated support/targets and observations are bound to this run; fine values are excluded from target attributes.|派生源支撑、目标和观测与本次结果绑定；细格数值不写入目标属性。
allocationArtifact|Allocation JSON|分配 JSON
pairArtifact|Paired validation JSON|双方法验证 JSON
sourceArtifact|Derived source GeoJSON|派生源 GeoJSON
targetArtifact|Derived target GeoJSON|派生目标 GeoJSON
observationArtifact|Derived observations CSV|派生观测 CSV`.split("\n").map(line=>{let [k,...a]=line.split("|");return [k,a]}));
const t=k=>words[k]?.[document.documentElement.lang==="zh-CN"?1:0]??k;
const ids=["csSize","csPosition","csOX","csOY","csCoarseReference","csIndicator","csUnit","csDate","csReference","csEncoding","csDelimiter","csDecimal","csID","csX","csY","csValue","csMissing","csZero"];
let key=null,opened=false,current=null,busy=false,gen=0,phase="ready",err="",coarse=null,pair=null,target=null,saved=null,selected=null;
let completedPayload=null,pinned=null,chain=null,chainBusy=false,chainGen=0,chainError="",chainSaved=null,chainSavedBlocked=false,chainRead=0,chainVerified=false,chainFormOpen=false;
let loadIndex={coarse:0,pair:0,target:0,saved:0,weight:0},weight=null,weightMeta=null,coarseClipReceipt=null;
const fileState={coarse:null,pair:null,target:null,saved:null,weight:null};
const controls={coarse:["csCoarseFile","csCoarseName","coarseCSV"],pair:["csPairFile","csPairName","pairEvidence"],target:["csTargetFile","csTargetName","target"],saved:["csSavedFile",null,"reopen"],weight:["csWeightFile","csWeightName","weightRaster"]};
function unset(kind){if(kind==="coarse"){coarse=null;coarseClipReceipt=null}else if(kind==="pair")pair=null;else if(kind==="target")target=null;else if(kind==="saved")saved=null;else {weight=weightMeta=null;q("csWeightInfo").textContent="";q("csWeightConfirm").checked=false}}
function clearFile(kind){++loadIndex[kind];unset(kind);fileState[kind]=null;let [id,name]=controls[kind];q(id).value="";if(name)q(name).textContent="";invalidate();sync()}
function fileBlocked(){return Object.values(fileState).some(x=>x?.state==="pending"||x?.state==="failed")}
function renderFiles(){let host=q("csFileStates");host.replaceChildren();for(const [kind,x] of Object.entries(fileState)){if(!x)continue;let row=document.createElement("div"),label=document.createElement("span"),button=document.createElement("button");label.textContent=t(controls[kind][2])+": "+x.name+(x.state==="pending"?" · "+t("filePending"):x.state==="failed"?" · "+t("fileRejected")+" "+(/exceeds/i.test(x.error)?t("fileLimit")+" ":"")+x.error:"");button.type="button";button.textContent=t("clearFile");button.dataset.clearFile=kind;button.onclick=()=>clearFile(kind);row.className=x.state==="failed"?"cs-file-error":"";row.append(label,button);host.append(row)}}
function fmt(v){return v==null?"—":Number.isFinite(v)?Number(v.toFixed(5)).toString():String(v)}
function pct(v){return v==null?"—":(v*100).toFixed(2)+"%"}
function invalidate(uncheck=true){chainInvalidate();completedPayload=null;gen++;if(current||busy)phase="stale";else phase="ready";current=null;busy=false;err="";selected=null;if(uncheck)q("csConfirm").checked=false}
function localize(){if(crossGuided){q("crossGuideHint").hidden=false;q("crossGuideHint").textContent=document.documentElement.lang==="zh-CN"?"① 细格文件与范围（可本地裁剪） → ② 粗格口径与权重原件 → ③ 同源受控实验。重建后直接进入跨尺度面板，仍须确认口径和权重。":"1 Fine-grid file and scope (local crop available) → 2 Coarse metadata and original weights → 3 Same-source controlled experiment. Rebuilding opens the cross-scale panel; confirmations remain required."}document.querySelectorAll("[data-cs]").forEach(el=>el.textContent=t(el.dataset.cs));q("csStatus").textContent=t(phase)+(err&&document.documentElement.lang==="zh-CN"?( /CRS|projected/i.test(err)?"请核对坐标系：": /scope|align|coarse side/i.test(err)?"请核对范围、格网边长与原点：": /unit|date|indicator/i.test(err)?"请核对统计单位、日期和指标：": /hash|seal|fingerprint|differs|binding/i.test(err)?"证据与当前输入不一致，请重新绑定原件：": /NoData|weight/i.test(err)?"请核对权重和有效覆盖：":"请核对输入与设置：")+err:err);renderFiles();window.GridProjectLocalize?.();window.GridReferenceLocalize?.()}
function sync(){
 const newKey=result?.evidence?.csv_conversion?.expected_cells!=null?result.evidence.sha256:null;
 if(newKey!==key){key=newKey;pinned=null;invalidate();opened=false;if((crossGuided||window.GridProjectActive?.())&&key){opened=true;let c=result.evidence.config;if(!q("csSize").value){q("csSize").value=Number(c.size_m)*10;q("csOX").value=c.origin_x;q("csOY").value=c.origin_y;q("csPosition").value=c.position}q("csConnectedMode").checked=true;q("csConnectedInput").open=true;q("csCoarseInput").open=true;if(window.GridProjectActive?.())q("csSavedFile").parentElement.open=true}}
 q("csOpen").hidden=!key;q("crossScalePanel").hidden=!key||!opened;
 q("csCRS").textContent=result?.evidence?.native_crs??"";
 const connected=q("csConnectedMode").checked;q("csWeightFields").hidden=!connected;q("csPairInput").hidden=connected;
 const weightOK=!!weight&&!!weightMeta&&q("csWeightBand").value&&q("csWeightUnit").value.trim()&&q("csWeightReference").value.trim()&&q("csWeightConfirm").checked;
 const ok=!!key&&opened&&q("csConfirm").checked&&!busy&&!fileBlocked()&&[...ids.slice(0,9)].every(x=>q(x).value.trim())&&(!coarse||["csID","csX","csY","csValue","csMissing","csZero"].every(x=>q(x).value.trim()))&&(connected?weightOK:((!pair&&!target)||(pair&&target)));
 let project=window.GridProjectGate?.()??{active:false,ready:true};q("csRun").disabled=!ok||project.active;q("csVerify").disabled=!ok||!saved||!project.ready||(project.active&&saved!==window.GridProjectExpected?.());q("csProjectSave").disabled=!current?.result?.controlled_benchmark||busy;
 q("csJSON").disabled=q("csCSV").disabled=!current||busy;q("csMapMode").disabled=!current?.result?.paired_import;
 if(!current?.result?.paired_import)q("csMapMode").value="publication";
 localize();q("csRun").textContent=t(connected?"connectedRun":"run");q("csControlledArtifacts").hidden=!current?.result?.controlled_benchmark;q("csRunBadge").hidden=!current?.result?.controlled_benchmark;
 for(const id of ["csAllocationJSON","csPairedJSON","csSourceGeo","csTargetGeo","csObservationCSV"])q(id).disabled=!current?.result?.controlled_benchmark||busy;
 window.ResearchWorkflowSync?.({fine:!!key,ready:ok&&connected,blocked:fileBlocked()||phase==="blocked",current:!!current?.result?.controlled_benchmark,busy,stale:phase==="stale",bundle:!!current?.research_bundle_base64&&!busy,error:current?.research_bundle_error}); renderChain();if(current)render();else{let c=q("csMap"),ctx=c.getContext("2d");ctx.clearRect(0,0,c.width,c.height);["csTotals","csTable","csMetrics","csLegend","csHash","csSelected"].forEach(x=>q(x).replaceChildren())}
}
window.CrossScaleSync=sync;
window.CrossScaleProjectEvidence=()=>current?.result?.controlled_benchmark?current:null;
window.CrossScaleProjectReset=()=>{pinned=null;for(const kind of Object.keys(controls))clearFile(kind);saved=null;invalidate();sync()};
window.CrossScaleProjectRestore=evidence=>{saved=evidence;invalidate();sync()};
q("csOpen").onclick=()=>{opened=true;let c=result.evidence.config;if(!q("csSize").value){q("csSize").value=Number(c.size_m)*10;q("csOX").value=c.origin_x;q("csOY").value=c.origin_y;q("csPosition").value=c.position}sync();q("crossScalePanel").scrollIntoView({block:"start"})};
q("csClose").onclick=()=>{opened=false;sync()};
for(let id of ids){q(id).oninput=()=>{invalidate();sync()};q(id).onchange=()=>{invalidate();sync()}}
q("csConfirm").onchange=()=>{invalidate(false);sync()};
q("csPreset").onclick=()=>{for(const [id,v] of Object.entries({csSize:"1000",csOX:"0",csOY:"0",csPosition:"center",csEncoding:"utf-8-sig",csDelimiter:";",csDecimal:".",csID:"GITTER_ID_1km",csX:"x_mp_1km",csY:"y_mp_1km",csValue:result.evidence.csv_conversion.mapping.value_field,csMissing:'[""]',csZero:'["-","–","−"]',csCoarseReference:"Destatis Zensus 2022 grid specification; verify 1km, EPSG:3035 and publication codes."}))q(id).value=v;invalidate();sync()};
async function load(kind,id,nameId){
 const local=++loadIndex[kind],file=q(id).files[0];
 if(kind==="coarse"){coarse=null;coarseClipReceipt=null}else if(kind==="pair")pair=null;else if(kind==="target")target=null;else saved=null;
 fileState[kind]=file?{state:"pending",name:file.name}:null;invalidate(kind!=="saved");sync();if(nameId)q(nameId).textContent="";if(!file)return;
 try{let limit=kind==="coarse"?5:kind==="target"?8:20;if(file.size>limit*1024*1024)throw Error("File exceeds "+limit+" MiB");let bytes=new Uint8Array(await file.arrayBuffer());if(local!==loadIndex[kind])return;
 let value;if(kind==="coarse"){let chunks=[];for(let i=0;i<bytes.length;i+=0x8000)chunks.push(String.fromCharCode(...bytes.subarray(i,i+0x8000)));value=btoa(chunks.join(""))}
 else value=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes);
 if(kind==="coarse"){coarse=value;coarseClipReceipt=window.GridClipReceipt?.(id,file)??null}else if(kind==="pair")pair=value;else if(kind==="target")target=value;else saved=value;if(nameId)q(nameId).textContent=file.name;fileState[kind]={state:"loaded",name:file.name};invalidate(kind!=="saved");sync();
 }catch(e){if(local===loadIndex[kind]){fileState[kind]={state:"failed",name:file.name,error:e.message};phase="blocked";err=e.message;sync()}}
}
q("csCoarseFile").onchange=()=>load("coarse","csCoarseFile","csCoarseName");q("csPairFile").onchange=()=>load("pair","csPairFile","csPairName");q("csTargetFile").onchange=()=>load("target","csTargetFile","csTargetName");q("csSavedFile").onchange=()=>load("saved","csSavedFile");
q("csConnectedMode").onchange=()=>{invalidate();sync()};
for(const id of ["csWeightBand","csWeightMode","csWeightUnit","csWeightReference"]){q(id).oninput=()=>{q("csWeightConfirm").checked=false;invalidate();sync()};q(id).onchange=q(id).oninput}
q("csWeightConfirm").onchange=()=>{invalidate();sync()};
q("csWeightFile").onchange=async()=>{let file=q("csWeightFile").files[0],local=++loadIndex.weight;weight=weightMeta=null;q("csWeightConfirm").checked=false;q("csWeightName").textContent="";q("csWeightInfo").textContent="";fileState.weight=file?{state:"pending",name:file.name}:null;invalidate();sync();if(!file)return;
 try{if(file.size>12*1024*1024)throw Error("GeoTIFF exceeds 12 MiB");let bytes=new Uint8Array(await file.arrayBuffer());if(local!==loadIndex.weight)return;let chunks=[];for(let i=0;i<bytes.length;i+=0x8000)chunks.push(String.fromCharCode(...bytes.subarray(i,i+0x8000)));let data=btoa(chunks.join("")),res=await fetch("/api/raster-zonal-preflight",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({raster_base64:data})}),meta=await res.json();if(local!==loadIndex.weight)return;if(!res.ok)throw Error(meta.error);weight=data;weightMeta=meta;q("csWeightName").textContent=file.name;q("csWeightBand").replaceChildren(...meta.bands.filter(b=>b.supported).map(b=>new Option(b.band+" · "+b.dtype,b.band)));q("csWeightInfo").textContent=meta.width+" × "+meta.height+" · "+meta.raster_crs;fileState.weight={state:"loaded",name:file.name};invalidate();sync()}catch(e){if(local===loadIndex.weight){fileState.weight={state:"failed",name:file.name,error:e.message};phase="blocked";err=e.message;sync()}}
};
function payload(){let e=result.evidence,coarseConfig={crs:e.native_crs,size_m:q("csSize").value,origin_x:q("csOX").value,origin_y:q("csOY").value,position:q("csPosition").value,metadata_reference:q("csCoarseReference").value,confirmed:true};
 return {fine_raw:raw,fine_config:e.config,fine_binding:{source_raw_sha256:e.source_raw_sha256,reconstruction_sha256:e.sha256,support_canonical_sha256:e.support_canonical_sha256},coarse_config:coarseConfig,coarse_raw:coarse?JSON.stringify({schema:"documented-grid-csv/1",csv_base64:coarse,...(coarseClipReceipt?{preclip:coarseClipReceipt}:{}),mapping:{encoding:q("csEncoding").value,delimiter:q("csDelimiter").value,decimal:q("csDecimal").value,id_field:q("csID").value,x_field:q("csX").value,y_field:q("csY").value,value_field:q("csValue").value,missing_tokens:JSON.parse(q("csMissing").value),zero_tokens:JSON.parse(q("csZero").value),scope:null,confirmed:true}}):null,agreement:{indicator:q("csIndicator").value,unit:q("csUnit").value,date:q("csDate").value,reference:q("csReference").value,confirmed:q("csConfirm").checked},paired_evidence:pair,target_raw:target}
}
async function run(reopen){if(fileBlocked()||q(reopen?"csVerify":"csRun").disabled)return;let token=++gen,oldKey=key;busy=true;chainInvalidate();completedPayload=null;current=null;phase="busy";err="";sync();try{let p=payload(),connected=q("csConnectedMode").checked;if(connected){delete p.paired_evidence;delete p.target_raw;p={reconciliation:p,raster_base64:weight,raster_config:{raster_crs:weightMeta.raster_crs,band:Number(q("csWeightBand").value),weight_mode:q("csWeightMode").value,weight_unit:q("csWeightUnit").value,metadata_reference:q("csWeightReference").value,not_fitted:q("csWeightConfirm").checked,confirmed:q("csWeightConfirm").checked}}}let route=connected?"/api/grid-controlled-benchmark":"/api/grid-cross-scale",res=await fetch(reopen?route+"-reopen":route,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(reopen?{payload:p,evidence:saved}:p)}),d=await res.json();if(token!==gen||key!==oldKey)return;if(!res.ok)throw Error(d.error??"Check failed");current=d;completedPayload=connected?p:null;phase=reopen?"verified":"done"}catch(e){if(token===gen){phase="blocked";err=e.message}}finally{if(token===gen){busy=false;sync()}}}
const rcWords={
 title:["Compare two weights","对照两种权重"],
 researchResult:["RESEARCH RESULTS","科研分析结果"],resultTitle:["Linked method comparison","多方法科研对照"],
 adjust:["Comparison options","对照选项"],edit:["Edit original inputs","编辑原始输入"],hideEdit:["Hide input settings","收起输入设置"],
 previous:["Single-run experiment","单次实验"],evidence:["Details & evidence","详细证据"],
 maeTitle:["Mean absolute error (MAE)","平均绝对误差（MAE）"],mapTitle:["Spatial signed error · shared scale","空间有符号误差 · 统一色标"],
 commonLegend:["Common sample · zero baseline","同一计分样本 · 零起点"],missing:["Not scored","未计分"], noScore:["No common numeric reference sample.","没有共同有效参考样本。"],
 rangeShort:["Deterministic widths, not probability intervals","确定性范围宽度（非概率区间）"],

 hint:["Keep the first completed experiment, change only the weight data and run again. Compare in place without exporting or editing CSV.","保留首次已计算结果，仅更换权重并再次运行；在此直接对照，不必导出或编辑 CSV。"],
 pin:["Keep current as Weight A","保留当前结果为权重 A"],clear:["Clear retained result","清除保留结果"],
 waiting:["Run a controlled experiment first.","请先运行一次受控实验。"],retained:["Weight A retained. Select a different weight and confirm it using the fields above.","已保留权重 A。请在上方选择不同权重并完成确认。"],
 compatible:["Both original results are ready for a linked same-source comparison.","两次原始结果已就绪，可直接执行同源对照。"],
 mismatch:["Source, grid or statistical definition changed; clear Weight A and start again.","原件、格网或统计口径已变化；请清除权重 A 后重新开始。"],
 sensitivity:["Also show deterministic sensitivity ranges (optional)","同时显示确定性敏感性范围（可选）"],
 rangeNotice:["Range = min/max of Uniform and each weight, not a probability, prediction or confidence interval. No outcome scoring.","范围为均匀法与各权重法的最小/最大值；不是概率、预测区间或置信区间，不计算观测覆盖率或评分。"],
 compare:["Compare both retained experiments","直接对照两次实验"],reopen:["Verify an earlier linked package","核验已有联动科研包"],
 reopenHint:["Extract chain.json from the earlier ZIP; rebuild A and B using the exact originals and same sensitivity choice first.","从旧 ZIP 解出 chain.json，先用原件重建 A、B 并选择原有范围设置。"],
 clearSaved:["Clear saved chain","清除旧证据"],verify:["Recompute and verify chain","重算核验整条证据链"],
 running:["Recomputing both originals…","正在从原件重算两次实验…"],done:["Linked comparison computed.","联动对照完成。"],verified:["Recomputed chain matches saved evidence.","重算证据链与保存结果一致。"],
 saved:["Saved chain selected; select Verify to check exact current sources.","已选择旧证据，点击核验以核对当前原件。"],
 sameSource:["Same-source, not independent validation. Missing ≠ zero.","同源对照，非独立验证；缺失不等于零。"],
 download:["Download research ZIP","下载科研复现包"],share:["Two original parent packages, comparison evidence and optional ranges; review derived data before sharing. Raw files remain separate.","包含两个父科研包、对照证据及可选范围；分享前审查衍生数据，原件另存。"],
 expected:["Expected","应有"],published:["Published","已发布"],unpublished:["Unpublished / missing","未发布 / 缺失"],common:["Scored","计分"],expectedLong:["All expected slots in the declared extent.","声明范围内全部应有格。"],publishedLong:["Published numeric slots, including published zero.","已发布的数值格，含发布的零值。"],unpublishedLong:["Unpublished slots / reported missing slots; neither is treated as zero.","未发布格／报告缺失格，均不按零值处理。"],commonLong:["Common valid reference-scored sample for all displayed methods.","全部展示方法共用的有效参考计分样本。"],
 model:["Method","方法"],uniform:["Uniform","均匀分配"],a:["Weight A","权重 A"],b:["Weight B","权重 B"],total:["Common total","共同样本合计"],width:["Deterministic mean width","确定性平均宽度"],weight:["Weight source","权重来源"]
};
Object.assign(rcWords,{pairedTitle:["Paired error distribution","配对误差分布"],pairedMap:["Absolute error change vs uniform","相对均匀基准的绝对误差变化"],inspectCell:["Inspect cell","查看网格"],chooseCell:["Select a cell","选择网格"],publishedCell:["Published numeric","已发布数值"],zeroCodeCell:["Published zero code (0)","已发布零值编码（0）"],visualTitle:["Method comparison","方法对照"],spatialTitle:["Spatial comparison","空间对照"],unpublishedCell:["Unpublished / not supplied","未发布 / 未提供"],reportedMissingCell:["Reported missing","报告缺失"],pairedCaption:["Absolute error minus uniform; negative = smaller, positive = larger on scored IDs. Not independent validation.","绝对误差减均匀基准；负值表示共同评分 ID 误差较小，正值较大。并非独立验证。"]});
let rcVisualKey=null,rcSelectedCell=null;
const rt=k=>rcWords[k][document.documentElement.lang==="zh-CN"?1:0];
function chainInvalidate(){++chainGen;chain=null;rcVisualKey=null;rcSelectedCell=null;chainBusy=false;chainError="";chainVerified=false;chainFormOpen=false;q("rcControls").open=true;q("csPrevious").open=true}
function chainReady(){return !!(pinned&&completedPayload&&current?.result?.controlled_benchmark&&!busy&&!chainBusy&&
 current.result.sha256!==pinned.expected_sha256&&JSON.stringify(pinned.payload.reconciliation)===JSON.stringify(completedPayload.reconciliation))}
function chainCurrent(){return current?.result?.controlled_benchmark&&completedPayload?{payload:completedPayload,expected_sha256:current.result.sha256}:null}
function renderChain(){
 const host=q("researchChain");host.hidden=!(pinned||chainCurrent());document.querySelectorAll("[data-rc]").forEach(el=>el.textContent=rt(el.dataset.rc));
 const ready=chainReady(),different=pinned&&completedPayload&&JSON.stringify(pinned.payload.reconciliation)!==JSON.stringify(completedPayload.reconciliation);
 q("rcPin").disabled=!!pinned||!chainCurrent()||busy||chainBusy;q("rcClear").hidden=!pinned;q("rcSecond").hidden=!pinned;
 q("rcPinned").textContent=pinned?rt(different?"mismatch":ready?"compatible":"retained")+" · "+rt("a")+": "+pinned.payload.raster_config.metadata_reference+" · "+pinned.expected_sha256.slice(0,12):rt("waiting");
 q("rcCompare").disabled=!ready||!!chainSaved||chainSavedBlocked;q("rcVerify").disabled=!ready||!chainSaved||chainSavedBlocked;
 q("rcStatus").textContent=chainBusy?rt("running"):chainError|| (chain?rt(chainVerified?"verified":"done"):chainSaved?rt("saved"):"");
 q("rcResults").hidden=!chain;q("rcBundle").disabled=!chain||!ready;
 const panel=q("crossScalePanel");panel.classList.toggle("rc-complete",!!chain);panel.classList.toggle("rc-editing",!!chain&&chainFormOpen);
 q("rcKicker").hidden=!chain;q("rcEdit").hidden=!chain;q("rcEdit").textContent=rt(chainFormOpen?"hideEdit":"edit");q("rcEdit").setAttribute("aria-expanded",String(chainFormOpen));q("rcTitle").textContent=rt(chain?"resultTitle":"title");
 if(!chain)return;
 const r=chain.result,tot=r.support.totals,s=r.scenario.sample;
 const cards=q("rcCounts");cards.replaceChildren();for(const [k,v] of [["expected",tot.expected],["published",tot.published],["unpublished",tot.unpublished+" / "+tot.reported_missing],["common",s.reference_scored_n]]){let el=document.createElement("details"),sum=document.createElement("summary"),x=document.createElement("span"),y=document.createElement("strong"),d=document.createElement("p");x.textContent=rt(k);y.textContent=v;d.textContent=rt(k+"Long");sum.append(y,x);el.append(sum,d);cards.append(el)}
 table(q("rcMethods"),[rt("model"),rt("total"),"MAE","RMSE","MARE"],r.scenario.models.map((m,i)=>[rt(["uniform","a","b"][i]),fmt(m.common_total),fmt(m.reference_metrics.mae),fmt(m.reference_metrics.rmse),pct(m.reference_metrics.mean_absolute_relative_error)]));
 q("rcRange").hidden=!r.interval;q("rcRange").textContent=r.interval?rt("rangeShort")+": "+r.interval.methods.map((m,i)=>rt(["a","b"][i])+" "+fmt(m.mean_width_common)).join(" / "):"";
 renderChainVisual(r);
 q("rcSources").replaceChildren(...r.parents.map(parent=>{let el=document.createElement("p");el.className="muted chain-source";el.textContent=rt("weight")+" "+parent.label+": "+parent.weight_config.metadata_reference+" · SHA "+parent.sha256.slice(0,12);return el}));
 q("rcHash").textContent=r.sha256;
}
function chainNode(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e}
function svgNode(tag,attrs){const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e}
function renderChainVisual(r){
 const names=["uniform","a","b"].map(rt),models=r.scenario.models,unit=r.support.agreement.unit,zh=document.documentElement.lang==="zh-CN",lang=document.documentElement.lang;
 if(rcVisualKey!==r.sha256){rcVisualKey=r.sha256;rcSelectedCell=null;q("rcChartMetric").value="mae";q("rcMapMetric").value="signed"}
 const pairedChart=q("rcChartMetric").value==="paired",pairedMap=q("rcMapMetric").value==="paired";
 q("rcChartTitle").textContent=rt("visualTitle");q("rcMapTitle").textContent=rt("spatialTitle");
 const mae=models.map(m=>m.reference_metrics?.mae??null),base=mae[0],maxMAE=Math.max(0,...mae.map(v=>v??0));
 const signed=v=>v==null?"—":(v>0?"+":"")+fmt(v);
 q("rcInsight").textContent=base==null?rt("noScore"):zh?"相较均匀法，A 的 MAE "+signed(mae[1]==null?null:mae[1]-base)+"，B "+signed(mae[2]==null?null:mae[2]-base)+"（"+unit+"）。":"MAE vs uniform: A "+signed(mae[1]==null?null:mae[1]-base)+", B "+signed(mae[2]==null?null:mae[2]-base)+" "+unit+".";
 if(pairedChart)window.ResearchVisuals.renderPaired(q("rcBars"),r.scenario,names,lang,"pairedAbs","all",id=>selectChainCell(r,id));
 else{delete q("rcBars").dataset.sampleN;q("rcBars").replaceChildren(...models.map((m,i)=>{let row=chainNode("div"),name=chainNode("span",names[i]),bar=chainNode("progress"),val=chainNode("strong",fmt(mae[i]));row.className="rc-bar";bar.max=maxMAE||1;bar.value=mae[i]??0;bar.setAttribute("aria-label",names[i]+" MAE "+fmt(mae[i]));if(mae[i]==null)bar.hidden=true;row.append(name,bar,val);return row}));}
 const slots=r.support.slots,rows=new Map(r.scenario.rows.map(row=>[row.stable_id,row])),b=r.support.native_scope_bounds;
 const value=(row,i)=>row?.errors[i]?(pairedMap?row.errors[i].absolute_error-row.errors[0].absolute_error:row.errors[i].signed_error):null;
 const max=Math.max(0,...r.scenario.rows.flatMap(row=>row.errors.map((e,i)=>Math.abs(value(row,i)??0))));
 const select=q("rcCellSelect");select.replaceChildren(new Option(rt("chooseCell"),""),...slots.map(slot=>new Option(slot.slot_id,slot.slot_id)));select.value=rcSelectedCell||"";select.setAttribute("aria-label",rt("inspectCell"));
 const dx=b[2]-b[0],dy=b[3]-b[1],plotH=Math.max(80,Math.min(220,220*dy/dx)),scale=Math.min(210/dx,(plotH-10)/dy),px=x=>110+(x-(b[0]+b[2])/2)*scale,py=y=>plotH/2-(y-(b[1]+b[3])/2)*scale;
 function color(v){if(v===0||max===0)return "#f6f7f5";const t=Math.abs(v)/max,neutral=[246,247,245],end=v<0?[33,102,172]:[178,71,35];return "rgb("+neutral.map((n,i)=>Math.round(n+(end[i]-n)*t)).join(",")+")"}
 q("rcMaps").replaceChildren(...names.map((name,i)=>{
  let card=chainNode("figure"),caption=chainNode("figcaption",name),svg=svgNode("svg",{viewBox:"0 0 220 "+plotH,role:"img","aria-label":name+" "+rt(pairedMap?"pairedMap":"mapTitle")});
  let defs=svgNode("defs",{}),pat=svgNode("pattern",{id:"rcMissing"+i,patternUnits:"userSpaceOnUse",width:6,height:6,patternTransform:"rotate(45)"});
  pat.append(svgNode("rect",{width:6,height:6,fill:"#e6eaed"}),svgNode("line",{x1:0,y1:0,x2:0,y2:6,stroke:"#a7b0b6","stroke-width":1.4}));defs.append(pat);svg.append(defs);
  for(const slot of slots){const row=rows.get(slot.slot_id),e=value(row,i),a=slot.native_bounds_xy;
   const rect=svgNode("rect",{x:px(a[0]),y:py(a[3]),width:(a[2]-a[0])*scale,height:(a[3]-a[1])*scale,fill:e==null?"url(#rcMissing"+i+")":color(e),stroke:"#a5b2b8","stroke-width":.6,"data-slot-id":slot.slot_id,"data-error":row?.errors[i]?.signed_error??"","data-map-value":e==null?"":e,"data-selected":String(slot.slot_id===rcSelectedCell)});rect.addEventListener("click",()=>selectChainCell(r,slot.slot_id));
   const title=svgNode("title",{});title.textContent=slot.slot_id+" · "+slot.publication_state+" · "+(e==null?rt("missing"):signed(e)+" "+unit);rect.append(title);svg.append(rect)
  }
  card.append(caption,svg);return card
 }));
 q("rcScaleMin").textContent=max===0?"0":signed(-max);q("rcScaleMax").textContent=signed(max);
 q("rcMapCaption").textContent=(pairedMap?rt("pairedCaption"):(zh?"估计值 − 已发布值":"Estimate − published value"))+" · "+unit+" · "+r.support.native_crs+" · "+fmt(b[2]-b[0])+" × "+fmt(b[3]-b[1])+" m · "+(zh?"中性色 = 0":"neutral = 0");
 selectChainCell(r,rcSelectedCell);

}
function selectChainCell(r,id){
 const slot=r.support.slots.find(c=>c.slot_id===id);
 rcSelectedCell=slot?.slot_id||null;q("rcCellSelect").value=rcSelectedCell||"";
 for(const e of q("rcMaps").querySelectorAll("rect[data-slot-id]"))e.dataset.selected=String(e.dataset.slotId===rcSelectedCell);
 const host=q("rcCellDetail");host.hidden=!slot;if(!slot){host.replaceChildren();return}
 const lang=document.documentElement.lang,names=["uniform","a","b"].map(rt);
 window.ResearchVisuals.inspectScenario(host,r.scenario,slot.slot_id,names,lang,"pairedAbs");
 const text=slot.publication_state==="published_value"?rt("publishedCell"):slot.publication_state==="published_zero_code"?rt("zeroCodeCell"):slot.publication_state==="reported_missing"?rt("reportedMissingCell"):rt("unpublishedCell");
 const state=chainNode("p",text);state.title=slot.publication_state;state.className="rv-small";host.insertBefore(state,host.children[1]||null);
}
q("rcChartMetric").onchange=()=>{if(chain)renderChainVisual(chain.result)};
q("rcMapMetric").onchange=()=>{if(chain)renderChainVisual(chain.result)};
q("rcCellSelect").onchange=()=>{if(chain)selectChainCell(chain.result,q("rcCellSelect").value)};
q("rcEdit").onclick=()=>{chainFormOpen=!chainFormOpen;renderChain();if(chainFormOpen)document.querySelector("#crossScalePanel .cs-form").scrollIntoView({block:"start"});else q("researchChain").scrollIntoView({block:"start"})};
q("rcPin").onclick=()=>{if(q("rcPin").disabled)return;pinned=chainCurrent();chainInvalidate();renderChain()};
q("rcClear").onclick=()=>{pinned=null;chainInvalidate();renderChain()};
q("rcSensitivity").onchange=()=>{chainInvalidate();renderChain()};
q("rcSaved").onchange=async()=>{let file=q("rcSaved").files[0],local=++chainRead;chainInvalidate();chainSaved=null;chainSavedBlocked=!!file;renderChain();if(!file)return;
 try{if(file.size>20*1024*1024)throw Error("Saved chain exceeds 20 MiB");let raw=await file.text();if(local!==chainRead)return;chainSaved=raw;chainSavedBlocked=false;renderChain()}catch(e){if(local===chainRead){chainError=e.message;renderChain()}}};
q("rcClearSaved").onclick=()=>{++chainRead;chainSaved=null;chainSavedBlocked=false;q("rcSaved").value="";chainInvalidate();renderChain()};
async function compareChain(reopen){
 if(q(reopen?"rcVerify":"rcCompare").disabled||!chainReady())return;
 let token=++chainGen,second=chainCurrent();chain=null;chainError="";chainBusy=true;chainVerified=false;renderChain();
 try{
  let res=await fetch("/api/grid-research-chain",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({a:pinned,b:second,sensitivity:q("rcSensitivity").checked,evidence:reopen?chainSaved:null})}),d=await res.json();
  if(token!==chainGen)return;if(!res.ok)throw Error(d.error??"Linked comparison failed");
  chain=d;chainVerified=reopen;chainFormOpen=false;q("rcControls").open=false;q("csPrevious").open=false;
 }catch(e){if(token===chainGen)chainError=e.message}
 finally{if(token===chainGen){chainBusy=false;renderChain();if(chain)q("researchChain").scrollIntoView({block:"start"})}}
}
q("rcCompare").onclick=()=>compareChain(false);q("rcVerify").onclick=()=>compareChain(true);
q("rcBundle").onclick=()=>{if(q("rcBundle").disabled||!chain)return;save(Uint8Array.from(atob(chain.bundle_base64),c=>c.charCodeAt(0)),"gis-linked-research.zip","application/zip")};
q("csRun").onclick=()=>run(false);q("csVerify").onclick=()=>run(true);
function save(data,name,type){const a=document.createElement("a"),url=URL.createObjectURL(new Blob([data],{type}));a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
q("csJSON").onclick=()=>{if(current&&!busy)save(current.evidence_json,"grid-cross-scale-evidence.json","application/json")};
q("csCSV").onclick=()=>{if(current&&!busy)save(current.csv,"grid-cross-scale-summary.csv","text/csv")};
for(const [id,k,name,type] of [["csAllocationJSON","allocation_json","controlled-allocation.json","application/json"],["csPairedJSON","paired_json","controlled-paired.json","application/json"],["csSourceGeo","source_geojson","controlled-source.geojson","application/json"],["csTargetGeo","target_geojson","controlled-target.geojson","application/json"],["csObservationCSV","observation_csv","controlled-observations.csv","text/csv"]])q(id).onclick=()=>{if(current?.result?.controlled_benchmark&&!busy)save(current[k],name,type)};
function table(host,cols,rows,keys){let tbl=document.createElement("table"),head=document.createElement("thead"),tr=document.createElement("tr");for(const h of cols){let th=document.createElement("th");th.textContent=t(h);tr.append(th)}head.append(tr);tbl.append(head);let body=document.createElement("tbody");rows.forEach((v,i)=>{let r=document.createElement("tr");if(keys?.[i]){r.dataset.coarseKey=keys[i];r.classList.toggle("selected",selected===keys[i]);r.tabIndex=0;r.onclick=()=>{selected=keys[i];render()};r.onkeydown=e=>{if(e.key==="Enter"){selected=keys[i];render()}}}for(let a of v){let td=document.createElement("td");td.textContent=a;td.title=String(a);r.append(td)}body.append(r)});tbl.append(body);host.replaceChildren(tbl)}
let mapHits=[];
function render(){
 const r=current.result,tt=r.totals;
 if(r.controlled_benchmark){let m=r.paired_import.full_metrics;q("csRunBadge").textContent=t("connectedSeal")+" · "+t("n")+": "+m.uniform.scored+" · MAE "+fmt(m.uniform.mae)+" / "+fmt(m.auxiliary.mae)}
 q("csTotals").replaceChildren();for(const [k,v] of [["expected",tt.expected],["published",tt.published],["unpublished",tt.unpublished],["reported_missing",tt.reported_missing],["fineTotal",tt.fine_published_total],["coarseTotal",tt.official_coarse_total],["delta",tt.comparable_difference]]){let card=document.createElement("div");card.className="card";let x=document.createElement("span"),y=document.createElement("strong");x.textContent=t(k);y.textContent=fmt(v);card.append(x,y);q("csTotals").append(card)}
 const chosen=r.groups.find(g=>g.coarse_key===selected);q("csSelected").textContent=chosen?chosen.coarse_key+" · "+chosen.native_bounds_xy.join(", ")+" · "+Object.entries(chosen.pair_status_counts).map(([k,v])=>t(k)+": "+v).join(" / "):t("click");
 table(q("csTable"),["group","expected","published","reported_missing","unpublished","zeroCount","positive","fineTotal","coarseTotal","coarseState","delta"],r.groups.map(g=>[g.coarse_key,g.expected,g.published,g.reported_missing,g.unpublished,g.zero,g.positive,fmt(g.fine_published_total),fmt(g.official_coarse_value),t(g.coarse_publication_state),fmt(g.published_difference)]),r.groups.map(g=>g.coarse_key));
 if(r.paired_import){const rows=[];for(const [k,mm,count] of [[t("all"),r.paired_import.full_metrics,r.totals.published],...r.groups.map(g=>[g.coarse_key,g.paired_metrics,g.published])])for(const v of ["uniform","auxiliary"]){const m=mm[v];rows.push([k,t(v),m.scored,m.relative_count,count-m.scored,fmt(m.mae),fmt(m.rmse),fmt(m.bias),pct(m.mean_absolute_relative_error)])}table(q("csMetrics"),["group","model","n","relN","excluded","mae","rmse","bias","mare"],rows)}
 else q("csMetrics").textContent=t("noPair");
 q("csHash").textContent=r.sha256+(r.controlled_benchmark?" · "+t("connectedSeal"):r.paired_import?" · "+t("pairSeal"):"");
 draw(r);
}
function draw(r){let c=q("csMap"),ctx=c.getContext("2d"),b=r.native_scope_bounds,s=Math.min((c.width-64)/(b[2]-b[0]),(c.height-64)/(b[3]-b[1])),px=x=>(x-(b[0]+b[2])/2)*s+c.width/2,py=y=>(-y+(b[1]+b[3])/2)*s+c.height/2,mode=q("csMapMode").value,max=Math.max(0,...r.cells.flatMap(a=>Object.values(a.model_errors??{}).map(Math.abs)));
 ctx.fillStyle="#eff5f5";ctx.fillRect(0,0,c.width,c.height);for(const a of r.cells){let [x0,y0,x1,y1]=a.native_bounds_xy,x=px(x0),y=py(y1),w=(x1-x0)*s,h=(y1-y0)*s,hatch=a.publication_state==="unpublished"||a.publication_state==="reported_missing",v=a.model_errors?.[mode];
 ctx.fillStyle=hatch?(a.publication_state==="unpublished"?"#dce2e7":"#f5d6b3"):mode==="publication"?(a.published_value===0?"#edf6f1":"#8ecac0"):v==null?"#bec9d0":v===0?"#edf6f1":v>0?"rgba(184,62,54,"+(.2+(max ? .75*Math.abs(v)/max : 0))+")":"rgba(39,102,173,"+(.2+(max ? .75*Math.abs(v)/max : 0))+")";
 ctx.fillRect(x,y,w,h);ctx.strokeStyle="#8fa3b1";ctx.lineWidth=1;ctx.strokeRect(x,y,w,h);if(hatch){ctx.save();ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();ctx.beginPath();for(let z=-h;z<w;z+=8){ctx.moveTo(x+z,y+h);ctx.lineTo(x+z+h,y)}ctx.stroke();ctx.restore()}}
 window.GridReferenceDraw?.(ctx,c,r,px,py,s,b);
 mapHits=[];for(const g of r.groups){let [x0,y0,x1,y1]=g.native_bounds_xy,x=px(x0),y=py(y1),w=(x1-x0)*s,h=(y1-y0)*s;ctx.strokeStyle=g.coarse_key===selected?"#e6952b":"#294e68";ctx.lineWidth=g.coarse_key===selected?5:3;ctx.strokeRect(x,y,w,h);mapHits.push({x,y,w,h,key:g.coarse_key})}
 q("csLegend").textContent=t(mode==="publication"?"legendPub":"legendErr")+(mode==="publication"?"":" ±"+fmt(max)+" "+r.agreement.unit)
}
q("csMapMode").onchange=()=>{if(current)render()};q("csMap").onclick=e=>{if(!current)return;let c=q("csMap"),b=c.getBoundingClientRect(),x=(e.clientX-b.left)*c.width/b.width,y=(e.clientY-b.top)*c.height/b.height;let hit=mapHits.find(h=>x>=h.x&&x<=h.x+h.w&&y>=h.y&&y<=h.y+h.h);if(hit){selected=hit.key;render()}};
sync();
})();
