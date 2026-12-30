"use strict";
(()=>{
const mode=new URLSearchParams(location.search).get("case");
if(!["flensburg","teaching"].includes(mode))return;
const teaching=mode==="teaching", endpoint=teaching?"/api/teaching-case":"/api/public-case";
const q=id=>document.getElementById(id);
const words={
  prepare:["How to obtain and verify exact inputs","获取与核验原件的步骤"],
  tryTeaching:["Run fictional teaching case without data","无需数据，直接运行教学案例"],
  downloadTeaching:["Download fictional originals","下载虚构原始文件"],
  title:["Research case: Flensburg","科研案例：弗伦斯堡"],
  badge:["Thesis-inspired • public data • reproducible subset","源于硕士研究 · 公开数据 · 可复现子实验"],
  purpose:["Can building-footprint weights improve redistribution of published building-age counts?","建筑轮廓权重能否改善已发布建筑年代数量的空间分配？"],
  limits:["Not a replication of building-level heat demand. Same-source census evaluation; absent cells are not zero.","并非逐栋建筑供热需求复现。同源普查评价，未发布不等于零。"],
  run:["Run public experiment","运行公开数据实验"],
  choose:["Or supply the 3 exact frozen input files","或选择三个原始冻结输入文件"],
  refs:["Sources, method and scope","数据来源、方法与边界"],
  sources:["Destatis Zensus 2022 (15 May 2022; data dictionary 3 April 2025), Germany attribution 2.0. Two separately frozen OSM footprint snapshots from 29 December 2026 (ODbL 1.0): residential and expanded residential tags. The square-root transformation is fixed, unfitted. Do not mix the two input packs.","德国联邦统计局 Zensus 2022（2022 年 5 月 15 日；2025 年 4 月 3 日数据字典），德国数据许可署名 2.0。两份独立冻结的 2026 年 12 月 29 日 OSM 轮廓快照（ODbL 1.0）：住宅标签及扩展住宅标签。平方根为预设未拟合变换，不混用两套文件。"],
  mapping:["Thesis workflow coverage","与原论文流程的对应关系"],
  stageA:["1 · Inventory / evidence fusion","1 · 建筑清单与证据整合"],
  stageB:["2 · Statistical spatial support","2 · 统计空间支持"],
  stageC:["3 · B0 / B1 heat demand scenarios","3 · B0 / B1 热需求情景"],
  stageD:["4 · B2 uncertainty distribution","4 · B2 不确定性分布"],
  stageE:["5 · External validation","5 · 外部验证"],
  aNote:["Partial: mapped OSM proxy only; no ALKIS/LoD1/ETHOS attribute assignment in this case.","部分实现：仅 OSM 轮廓代理，不是 ALKIS/LoD1/ETHOS 属性整合。"],
  bNote:["Executable: 100 m / 1 km support, two predeclared weights and common-sample error diagnostics.","可运行：100 m / 1 km 支持、两种预先声明的权重、共同样本误差诊断。"],
  cNote:["Not executed: thesis-specific TABULA intensity, area denominator, and attribute evidence needed.","未运行：需论文专用 TABULA 强度、面积分母与属性证据。"],
  dNote:["Partial: deterministic sensitivity ranges only, not the thesis Monte Carlo distribution.","部分实现：仅确定性敏感性范围，不是论文蒙特卡洛分布。"],
  eNote:["Not executed: restricted external records, not independent heat observations here.","未运行：外部资料受限，本案例没有独立热需求观测。"],
  ready:["The local frozen files are ready. No internet requests.","本地冻结文件就绪，无外网请求。"],
  unavailable:["No frozen local pack. Select the three exact files, or prepare them as documented.","本地未配置冻结数据包。可选择三个精确原件，或按文档准备。"],
  verified:["Input SHA-256 verified","输入 SHA-256 已校验"],
  reading:["Checking source files…","正在核验源文件…"],
  reconstruct:["Reconstructing 100 m grid…","正在重建 100 m 网格…"],
  reconcile:["Reconciling official 1 km totals…","正在核对官方 1 km 总量…"],
  first:["Running uniform and residential weights…","正在运行均匀及住宅权重…"],
  second:["Running square-root alternative…","正在运行平方根备选权重…"],
  compare:["Comparing methods and sensitivity…","正在比较方法及敏感性…"],
  done:["Experiment complete. Inspect maps and download evidence. Editing settings creates a new experiment.","实验完成，可查看地图并下载证据。修改参数将开始新的实验。"],
  changed:["Settings changed: the previous public-case status is no longer current.","参数已更改：原公开实验状态不再适用。"],
  failed:["Case could not complete. Reload to restart. Existing tools remain available.","实验未完成，请刷新重试；现有工具仍可用。"],
  invalid:["Wrong or modified file. Use the exact names, sizes and SHA-256 listed below.","文件错误或被修改。请使用下列名称、大小和 SHA-256 完全相同的文件。"],
  hashes:["Exact frozen inputs","原始冻结输入"],
  preparing:["Checking local case availability…","正在检查本地案例数据…"],
  reset:["Start again","重新开始"],
  methodKey:["Weight A = mapped footprint density · Weight B = square root of A, predeclared","权重 A = 已绘制建筑轮廓密度 · 权重 B = A 的平方根（预设）"],
  dataNote:["No raw source files are included in the exported evidence ZIP. Exact inputs must be retained for replay.","证据 ZIP 不包含原始文件，复现需保留精确原件。"]
};
if(teaching)Object.assign(words,{
 title:["Teaching case: fictional grid","教学案例：虚构格网"],
 badge:["SYNTHETIC · NO REAL OBSERVATIONS","合成数据 · 无真实观测"],
 purpose:["Compare three methods on six fictional published values and expose missing cells.","在六个虚构发布值上比较三种方法，区分未发布格。"],
 limits:["No real-world census, building or heat-demand records; learn the method, not the thesis results.","无真实普查、建筑或供热需求数据；仅用于学习方法，不是论文结果。"],
 run:["Run teaching experiment","运行教学实验"],
 ready:["Fictional inputs are included and ready. No internet requests.","附带的虚构数据已就绪，无外网请求。"],
 unavailable:["Teaching inputs unavailable. Install the generic requirements.","教学数据不可用，请安装通用分析依赖。"],
 sources:["Six invented grid values, two invented coarse counts and two synthetic density TIFFs. No external records or source attribution needed.","六个虚构细格值、两个虚构粗格值、两份合成权重 TIFF，未使用外部数据。"],
 methodKey:["Weight A = fictional density · Weight B = square root of A","权重 A = 虚构密度 · 权重 B = A 的平方根"],
 dataNote:["Re-run the same teaching originals or download them here. The result is not a real observation.","可在此下载原始合成数据并重跑。结果不代表真实观测。"]
});
let manifest=null, picked=null, running=false, finished=false, rejectedInput=false, statusKey="preparing";
const t=k=>words[k]?.[document.documentElement.lang==="zh-CN"?1:0]??k;
const panel=q("flensburgCase");panel.hidden=false;
if(teaching){
 q("caseHelpLinks").hidden=true;q("teachingHelp").hidden=false;
 q("realCaseAttribution").hidden=true;q("thesisCaseMapping").hidden=true;
 q("caseFiles").parentElement.hidden=true;
 panel.querySelector("[data-case-text=reset]").href="/grid-support?cross-scale=1&case=teaching";
}
const methodKey=document.createElement("p");methodKey.className="flow-bound";methodKey.hidden=true;q("rcResults").insertBefore(methodKey,q("rcScope").nextSibling);
function localize(){
 for(const el of panel.querySelectorAll("[data-case-text]"))el.textContent=t(el.dataset.caseText);
 q("caseStatus").textContent=t(statusKey);methodKey.textContent=t("methodKey");methodKey.hidden=statusKey!=="done";
}
function report(k){statusKey=k;localize();}
function gate(){q("caseRun").disabled=running||finished||rejectedInput||!manifest||(!manifest.provided_locally&&!picked);q("caseFiles").disabled=running||finished;}
function lock(on){
 for(const el of document.querySelectorAll("main > :not(#flensburgCase)"))el.inert=on;
 q("lang").disabled=on;
}
new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function wait(fn,label,ms=120000){
 const start=performance.now();
 while(!fn()){if(performance.now()-start>ms)throw Error(label);await sleep(75);}
}
function field(id,v){
 const el=q(id);el.value=v;el.dispatchEvent(new Event("input",{bubbles:true}));el.dispatchEvent(new Event("change",{bubbles:true}));
}
function check(id){const el=q(id);if(!el.checked)el.click();}
function fillFile(id,file){
 const dt=new DataTransfer();dt.items.add(file);const el=q(id);el.files=dt.files;el.dispatchEvent(new Event("change",{bubbles:true}));
}
function click(id){const el=q(id);if(!el||el.disabled)throw Error(id);el.click();}
async function digest(file){return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await file.arrayBuffer())),b=>b.toString(16).padStart(2,"0")).join("");}
async function verify(files){
 if(files.length!==3)throw Error("wrong inputs");
 const byName=new Map(files.map(f=>[f.name,f]));
 const hashes=new Map();
 for(const f of files){if(f.size>24*1024*1024)throw Error("size");hashes.set(f.name,await digest(f));}
 const pack=manifest.packs.find(p=>p.files.every(spec=>byName.get(spec.name)?.size===spec.bytes&&hashes.get(spec.name)===spec.sha256));
 if(!pack)throw Error("hash mismatch or mixed packs");
 return {files:byName,pack:pack.id};
}
async function localFiles(){
 return Promise.all(manifest.files.map(async spec=>{
  const res=await fetch(endpoint+"/file/"+spec.name,{cache:"no-store"});
  if(!res.ok)throw Error("local file unavailable");
  return new File([await res.arrayBuffer()],spec.name);
 }));
}
q("caseFiles").onchange=async()=>{
 if(running||finished)return;
 picked=null;running=true;gate();report("reading");
 try{picked=await verify([...q("caseFiles").files]);rejectedInput=false;q("casePack").textContent=picked.pack;report("verified");}
 catch(_){rejectedInput=true;q("caseFiles").value="";q("casePack").textContent="";report("invalid");}
 finally{running=false;gate();}
};
async function clip(kind,member,expected){
 if(kind==="coarse"){click("csClipOpen");click("clipBoundsPreset");}
 // Reuse the same source archive, changing only the selected ZIP member.
 await wait(()=>[...q("clipMember").options].some(o=>o.textContent===member),"member");
 const opt=[...q("clipMember").options].find(o=>o.textContent===member);field("clipMember",opt.value);
 check("clipConfirm");await wait(()=>!q("clipRun").disabled,"clip");
 click("clipRun");let target=kind==="coarse"?"csCoarseFile":"source";
 await wait(()=>{let f=q(target).files[0],r=f&&window.GridClipReceipt?.(target,f);return r?.selected_records===expected&&q(kind==="coarse"?"csCoarseName":"sourceName").textContent===f.name},"clipping and source load");
}
async function model(file,reference){
 fillFile("csWeightFile",file);
 await wait(()=>q("csWeightName").textContent===file.name&&q("csWeightBand").options.length===1&&q("csWeightBand").value,"raster metadata");
 field("csWeightUnit","relative density");
 field("csWeightReference",reference);
 check("csWeightConfirm");check("csConfirm");
 await wait(()=>!q("csRun").disabled,"run readiness");
 click("csRun");
 await wait(()=>!q("csBundle").disabled,"model result");
}
q("caseRun").onclick=async()=>{
 if(running||finished)return;
 running=true;gate();lock(true);report("reading");
 let processing=false;
 try{
  const verified=picked||await verify(await localFiles()),files=verified.files;
  const profile=verified.pack==="dec29-expanded-residential"?"expanded residential tags":"residential tags";
  q("casePack").textContent=verified.pack;
  processing=true;
  report("reconstruct");click("csvZensus");
  if(teaching){for(const [id,v] of Object.entries({csvID:"id",csvX:"x",csvY:"y",csvValue:"count",csvZero:"[]",metadata:"Fictional 100 m centre lattice; EPSG:3035. Teaching only."}))field(id,v);}
  field("csvScope",teaching?"[43210,32100,43230,32110]":"[42820,35190,42850,35200]");click("clipBoundsPreset");
  fillFile("clipFile",files.get(teaching?"teaching-grid.zip":"census.zip"));
  await clip("fine",teaching?"fine.csv":"Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_100m-Gitter.csv",teaching?6:141);
  check("confirm");check("csvConfirmed");await wait(()=>!q("run").disabled,"fine grid ready");click("run");
  await wait(()=>!q("crossScalePanel").hidden&&!q("csPreset").disabled,"fine grid");
  report("reconcile");click("csPreset");
  if(teaching){for(const [id,v] of Object.entries({csID:"id",csX:"x",csY:"y",csValue:"count",csZero:"[]",csCoarseReference:"Fictional 1 km aligned centre lattice; teaching only"}))field(id,v);}
  field("csIndicator",teaching?"Fictional count":"Buildings constructed before 1919");field("csUnit",teaching?"fictional counts":"buildings");field("csDate",teaching?"2000-01-01":"2022-05-15");field("csReference",teaching?"Fictional teaching values; same-source illustration":"Destatis Zensus 2022 published grid");
  await clip("coarse",teaching?"coarse.csv":"Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_1km-Gitter.csv",teaching?2:3);
  if(!q("csConnectedMode").checked)check("csConnectedMode");
  report("first");await model(files.get(teaching?"teaching-density.tif":"residential-footprint-density.tif"),teaching?"Fictional density A, preset teaching weights":"OSM mapped footprint density, "+profile+", Dec 29 2026, predeclared");click("rcPin");
  report("second");await model(files.get(teaching?"teaching-root.tif":"sqrt-residential-density.tif"),teaching?"Square root of fictional density A, deterministic transform":"Square root of the same OSM density, "+profile+", deterministic transform, no fitting");
  report("compare");check("rcSensitivity");click("rcCompare");
  await wait(()=>!q("rcBundle").disabled&&!q("rcResults").hidden,"comparison");
  finished=true;report("done");
  q("researchChain").scrollIntoView({block:"start"});
 }catch(error){q("caseStatus").dataset.failedStage=statusKey;console.warn("Public case blocked at",statusKey,error.message);finished=processing;report(processing?"failed":"invalid");}
 finally{running=false;lock(false);gate();}
};
// A completed case remains an historical event, not an endorsement of later settings.
document.querySelector("main").addEventListener("change",e=>{
 if(!running&&finished&&statusKey==="done"&&!panel.contains(e.target)&&
 ["gridSetup","crossScalePanel","projectPanel"].some(id=>q(id)?.contains(e.target))&&
 e.target.matches("input,textarea,select")&&!["rcMapMetric","rcChartMetric","rcCellSelect","rcPairSubset","csMapMode"].includes(e.target.id)){
   report("changed");
 }
});
(async()=>{
 try{
  const res=await fetch(endpoint,{cache:"no-store"});if(!res.ok)throw Error("manifest");
  manifest=await res.json();if(manifest.case_id!==(teaching?"synthetic-teaching-v1":"flensburg-public-building-era-v1")||manifest.packs.length!==(teaching?1:2))throw Error("manifest");
  for(const pack of manifest.packs){let title=document.createElement("li");title.textContent=pack.id;q("caseHashes").append(title);for(const s of pack.files){let li=document.createElement("li");li.textContent=s.name+" · "+s.bytes.toLocaleString("en")+" B · "+s.sha256;q("caseHashes").append(li);}}
  q("casePack").textContent=manifest.local_pack||"";
  report(manifest.provided_locally?"ready":"unavailable");
 }catch(_){report("unavailable");manifest=null;}
 gate();
})();
localize();
})();

