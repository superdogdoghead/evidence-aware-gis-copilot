"use strict";
const $=id=>document.getElementById(id);
const words={
 home:["All tools","全部功能"],page:["Project workbench","项目工作台"],language:["Language","语言"],eyebrow:["LOCAL RESEARCH · SHARED SOURCES","本地研究 · 共享数据源"],title:["Import once. Investigate twice.","一次导入，连续分析"],lead:["Reuse the same local GeoJSON sources in polygon and point review.","同一份本地 GeoJSON 数据可用于面复核和点面复核。"],
 open:["Open manifest","打开项目清单"],save:["Save manifest","保存项目清单"],new:["New project","新建项目"],privacy:["Files stay in this project tab's memory. Exported manifest contains source and run fingerprints only; reopen requires exact-source rebind. Full evidence is downloaded inside each analysis.","源文件只保留在本项目标签页内存中；清单仅存元数据及结果指纹，重开需重新绑定相同文件。完整证据请在各分析模块下载。"],
 sources:["1. Sources","1. 数据源"],add:["Add / rebind files","添加 / 重新绑定文件"],name:["Project name","项目名称"],limits:["GeoJSON Point or Polygon only · 16 MiB per file · 48 MiB per project · up to 12 sources.","仅 GeoJSON 点/面 · 单文件 ≤16 MiB · 项目 ≤48 MiB · 最多 12 个数据源。"],analysis:["2. Analysis","2. 分析"],
 polygon:["Polygon correspondence","面空间对应复核"],primary:["Primary polygon","主面图层"],comparison:["Comparison polygon","参考面图层"],launchPolygon:["Open polygon review ↗","打开面复核 ↗"],point:["Point-to-polygon evidence","点面证据复核"],pointSource:["Source points","源点图层"],target:["Target polygon","目标面图层"],launchPoint:["Open point review ↗","打开点面复核 ↗"],
 binding:["Confirm selected roles before opening. Two polygons are suggested in import order. Tasks use original sources, not prior outputs. A new polygon workspace invalidates the old one.","打开前请确认所选角色。若恰有两个面图层，按导入顺序预填建议角色。各任务使用原始来源，不使用先前结果；新开面复核会使旧工作区失效。"],
 runs:["3. Recorded results","3. 已记录结果"],evidence:["Fingerprints only · not full evidence","仅指纹 · 非完整证据"],boundaries:["Scope & interpretation","范围与解释"],scope:["Original files are retained only in the open project tab, never sent to an external service. Local analyses read them through the existing loopback APIs. Only geometry and source-CRS profile is checked on import. The project is not a map editor or a full project archive. Recorded results are immutable computation references, not reviewed truth, saved annotations or revalidated outputs. Download the full evidence from each analysis before closing it. Rebind the exact bytes to reopen sources safely.","原始文件仅保留在打开的项目标签页，不会发送给外部服务；分析通过现有本地回环 API 读取。导入只检查几何与源 CRS 元数据。本项目并非地图编辑器或完整项目归档。记录仅为固定的计算引用，不代表真值、人工复核完成、已保存批注或重新验证的结果。关闭分析之前请下载完整证据。重开时须绑定字节完全相同的文件。"],
 empty:["No sources yet. Add local GeoJSON.","暂无数据源，请添加本地 GeoJSON。"],noRuns:["Run a compatible analysis, then record its current result back to this project.","运行兼容的分析后，将当前结果记录回本项目。"],ready:["In memory","已绑定"],waiting:["Needs rebind","待重新绑定"],remove:["Remove","移除"],choose:["Select a source","选择数据源"],details:["Fingerprint & metadata","指纹与元数据"],features:["features","要素"],valid:["valid","有效"],invalid:["invalid","无效"],pointRole:["Point","点"],polyRole:["Polygon","面"],recorded:["Recorded · inputs bound","已记录 · 输入已绑定"],historical:["Historical · input unavailable","历史记录 · 输入未绑定"],sourceChanged:["A different file has the same name as an existing source. Remove it explicitly before adding a replacement.","存在同名但字节不同的源文件。请先明确移除原记录，再添加替换文件。"],sourceMismatch:["Same SHA but metadata differs; source cannot be rebound.","SHA 相同但元数据不同，无法重绑。"],tooLarge:["File too large or project limit exceeded.","文件超限或超过项目容量。"],already:["Already bound","已经绑定"],added:["Imported / rebound","已导入 / 重绑"],working:["Checking files locally…","正在本地检查文件…"],sealed:["Manifest downloaded; no original data included.","已下载清单，不含原始数据。"],opened:["Manifest opened. Rebind the exact original bytes; records are historical until inputs are available.","已打开清单。请重新绑定完全相同的源文件；绑定前结果记录为历史。"],popup:["Task opened in a new tab; linked sources are preloaded. Record results there, and download complete evidence separately.","分析已在新标签页打开，并预载关联数据。在分析页记录结果，另行下载完整证据。"],blocked:["The task tab was blocked by the browser.","浏览器阻止了任务标签页。"],record:["Recorded result fingerprint","已记录结果指纹"],wrong:["Rejected result: this task or source binding no longer matches the project.","拒绝记录：任务或源绑定与项目不再一致。"],confirmNew:["Start a new project? Open analysis tabs will no longer be able to record to this project.","新建项目？打开的分析标签页将无法继续向本项目记录。"],confirmRemove:["Remove this source? Previous references remain historical; their original inputs will not be available.","移除此数据源？既有结果引用保留为历史记录，原输入不再可用。"],confirmOpen:["Replace the current project inventory? Unsaved manifest changes will be lost.","替换当前项目清单？未保存的清单修改将丢失。"],runLimit:["Project reached the 24-run reference limit.","项目已达到 24 条结果引用上限。"],alreadyRun:["This exact run has already been recorded.","已记录该完全相同的计算结果。"],sourceName:["Filename","文件名"],caseCount:["Cases","案例"],candidateCount:["Candidate pairs","候选关系"],noCandidate:["No candidate","无候选"],pointCount:["Points","点"],eligible:["Eligible","内部候选"],review:["Review","复核"],unmatched:["Unmatched","无候选"],method:["Method fingerprint","方法指纹"],resultHash:["Result fingerprint","结果指纹"],sourceHash:["Input fingerprints","输入指纹"]
};
Object.assign(words,{
 title:["Research experiments","\u79d1\u7814\u5b9e\u9a8c"],lead:["Select originals once. Compare, replay and hand off point-review runs.","\u4e00\u6b21\u5bfc\u5165\u539f\u4ef6\uff0c\u5bf9\u6bd4\u3001\u91cd\u73b0\u5e76\u4ea4\u63a5\u70b9\u9762\u590d\u6838\u5b9e\u9a8c\u3002"],
 save:["Export handoff","\u5bfc\u51fa\u4ea4\u63a5"],privacy:["Local sources stay in memory. Handoff includes names, run settings and point-review notes, not raw geometries. Check notes before sharing.","\u672c\u5730\u6e90\u4ec5\u4fdd\u7559\u5728\u5185\u5b58\u3002\u4ea4\u63a5\u6587\u4ef6\u542b\u540d\u79f0\u3001\u8bbe\u7f6e\u548c\u70b9\u9762\u590d\u6838\u5907\u6ce8\uff0c\u4e0d\u542b\u539f\u59cb\u51e0\u4f55\u3002\u5206\u4eab\u524d\u8bf7\u68c0\u67e5\u5907\u6ce8\u3002"],
 evidence:["Point experiments + polygon references","\u70b9\u9762\u5b9e\u9a8c + \u9762\u9762\u5f15\u7528"],
 scope:["Handoff records source bytes, exact point configuration, software versions, result fingerprint, saved notes and category sequence. Rebinding alone does not reproduce anything; use Replay. A replay checks the original computation and notes against the saved record, not their accuracy or authorship. Polygon runs retain references only and require their own full export. Checksums are integrity checks, not signatures. No external API or original source bytes are used in a handoff file.","\u4ea4\u63a5\u6587\u4ef6\u4fdd\u5b58\u539f\u4ef6\u6307\u7eb9\u3001\u70b9\u9762\u53c2\u6570\u3001\u8f6f\u4ef6\u7248\u672c\u3001\u7ed3\u679c\u6307\u7eb9\u3001\u5907\u6ce8\u548c\u5206\u7c7b\u3002\u91cd\u65b0\u7ed1\u5b9a\u4e0d\u662f\u91cd\u7b97\uff1b\u8bf7\u70b9\u51fb\u91cd\u73b0\u3002\u91cd\u73b0\u53ea\u9a8c\u8bc1\u8ba1\u7b97\u4e0e\u4fdd\u5b58\u5907\u6ce8\u4e00\u81f4\uff0c\u4e0d\u8bc1\u660e\u51c6\u786e\u6027\u6216\u4f5c\u8005\u8eab\u4efd\u3002\u9762\u9762\u4ec5\u4fdd\u5b58\u5f15\u7528\uff0c\u9700\u5355\u72ec\u5bfc\u51fa\u3002\u6821\u9a8c\u7801\u4e0d\u662f\u7b7e\u540d\u3002"],
 popup:["Task opened. Record point results with notes or polygon fingerprints; full evidence remains available inside the task.","\u5df2\u6253\u5f00\u4efb\u52a1\u3002\u8bb0\u5f55\u70b9\u9762\u7ed3\u679c\u548c\u5907\u6ce8\u6216\u9762\u9762\u6307\u7eb9\uff0c\u4efb\u52a1\u5185\u4ecd\u53ef\u5bfc\u51fa\u5b8c\u6574\u8bc1\u636e\u3002"],
 compareRuns:["Compare recorded experiments","\u6bd4\u8f83\u5df2\u8bb0\u5f55\u7684\u5b9e\u9a8c"],replay:["Replay & inspect","\u91cd\u73b0\u4e0e\u67e5\u770b"],replayed:["Recomputed in this session","\u672c\u6b21\u7ed3\u679c\u5df2\u91cd\u7b97"],replayPending:["Recomputing from original files...","\u6b63\u4ece\u539f\u4ef6\u91cd\u7b97..."],replayFailed:["Replay failed: ","\u91cd\u73b0\u5931\u8d25\uff1a"],notes:["Saved notes","\u5df2\u4fdd\u5b58\u5907\u6ce8"],radius:["Radius","\u534a\u5f84"],semantics:["Point semantics","\u70b9\u8bed\u4e49"],compareEmpty:["Record two point runs using the same ordered sources and software.","\u8bf7\u8bb0\u5f55\u4e24\u6b21\u76f8\u540c\u539f\u4ef6\u548c\u8f6f\u4ef6\u7248\u672c\u7684\u70b9\u9762\u5b9e\u9a8c\u3002"],before:["Before","\u6bd4\u8f83\u57fa\u51c6"],after:["After","\u6bd4\u8f83\u65b9\u6848"],changedCategory:["Points changed category","\u5206\u7c7b\u53d8\u5316\u7684\u70b9"],transition:["Category changes","\u5206\u7c7b\u8f6c\u6362"],noChange:["No category changes","\u65e0\u5206\u7c7b\u53d8\u5316"],noParam:["No computational setting changes","\u8ba1\u7b97\u8bbe\u7f6e\u672a\u53d8"],sameInput:["Same ordered original files and analysis software","\u76f8\u540c\u987a\u5e8f\u539f\u4ef6\u548c\u5206\u6790\u8f6f\u4ef6"],unverifiedCompare:["Recorded comparison, not yet replayed","\u8bb0\u5f55\u5bf9\u6bd4\uff0c\u5c1a\u672a\u91cd\u7b97"],verifiedCompare:["Both computations reproduced this session","\u672c\u6b21\u5df2\u91cd\u73b0\u4e24\u6b21\u8ba1\u7b97"],noteWarning:["Notes belong to their own run. Candidate change is not an accuracy gain.","\u5907\u6ce8\u53ea\u5c5e\u4e8e\u539f\u5b9e\u9a8c\u3002\u5019\u9009\u53d8\u5316\u4e0d\u4ee3\u8868\u7cbe\u5ea6\u63d0\u5347\u3002"],showChanged:["Changed point keys (first 100)","\u53d8\u5316\u70b9\u7f16\u53f7\uff08\u524d100\u4e2a\uff09"],savedPoint:["Point experiment","\u70b9\u9762\u5b9e\u9a8c"],noNotes:["No notes","\u65e0\u5907\u6ce8"],software:["Software binding","\u8f6f\u4ef6\u7ed1\u5b9a"],referenceOnly:["Reference only","\u4ec5\u5f15\u7528"],exact:["Exact input rebind required","\u9700\u91cd\u65b0\u7ed1\u5b9a\u5b8c\u5168\u76f8\u540c\u539f\u4ef6"],point_crs:["Point CRS override","\u70b9 CRS \u8986\u76d6"],polygon_crs:["Polygon CRS override","\u9762 CRS \u8986\u76d6"],radius_m:["Radius (m)","\u534a\u5f84 (m)"],point_semantics:["Point semantics","\u70b9\u8bed\u4e49"],automatic:["Declared/default","\u58f0\u660e/\u9ed8\u8ba4"],observation:["Observation","\u89c2\u6d4b\u70b9"],representative:["Representative","\u4ee3\u8868\u4f4d\u7f6e"]
});
const healthMode=location.pathname==="/health";
const sourceHealth=new Map(),healthFailures=new Map();
if(healthMode){
 document.body.classList.add("health-page");
 for(const n of document.querySelectorAll("[data-health-only]"))n.hidden=false;
 Object.assign(words,{
  page:["Data health","数据健康"],eyebrow:["CHECK FIRST · LOCAL DATA","先检查 · 本地数据"],
  title:["Check your data before analysis.","分析前先检查数据。"],lead:["Identify risks, then reuse the original source in review.","定位风险，再直接使用原件进入复核。"],
  privacy:["Read-only diagnosis. No file edits or guessed units. GeoPackage: polygon expert review instead.","只读检查，不修改文件或推断单位。GeoPackage 请使用面复核专家入口。"],
  sources:["1. Check sources","1. 检查数据源"],analysis:["2. Continue to evidence review","2. 进入证据复核"],
  add:["Choose local data","选择本地数据"],limits:["GeoJSON Point / Polygon FeatureCollection · ≤16 MiB per file · ≤300 field names","点／面 GeoJSON FeatureCollection · 单文件 ≤16 MiB · 最多300个字段名"],gpkg:["GeoPackage / expert polygon review →","GeoPackage／面复核专家入口 →"],scope:["Checks cover UTF-8 GeoJSON Point or Polygon FeatureCollections only. Imported bytes are held in this tab, not in the manifest. Health results are transient; rebind exact originals to recompute. Bounds do not establish completeness. The analysis workspace handles specific CRS/matching declarations separately.","仅检查 UTF-8 点／面 GeoJSON FeatureCollection。原件保留于本标签页，不写入清单；重绑定相同原件后重查。范围不代表完整性。实际分析另行确认具体 CRS 与匹配定义。"]
 });
}
words.binding=["Confirm roles before opening. Two polygons are suggested in import order. Each task uses original sources, not prior outputs. Polygon tabs are independent.","打开前请确认角色。两个面图层按导入顺序预填建议角色。各任务使用原件而非已有结果；各面复核标签页相互独立。"];
let lang=localStorage.getItem("gis-copilot-language")==="zh-CN"?"zh-CN":"en",busy=false;
const tr=k=>words[k]?.[lang==="zh-CN"?1:0]||k;
const el=(tag,text,cls)=>{const a=document.createElement(tag);if(text!=null)a.textContent=text;if(cls)a.className=cls;return a};
const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
const initial=()=>({schema:"gis-workbench/1",project_id:random(),title:"Spatial research",sources:[],runs:[]});
let project=initial(),files=new Map(),launches=new Map(),changed=false,verified=new Set(),compareChoice=[];
function status(text,error=false,where="status"){$(where).textContent=text;$(where).className=error?"p-error":""}
async function call(path,body){const r=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}),d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d}
async function hash(file){return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await file.arrayBuffer())),b=>b.toString(16).padStart(2,"0")).join("")}
function sourceBound(s){return files.has(s.sha256)}
function boundRun(r){return r.sources.every(h=>files.has(h)&&project.sources.some(s=>s.sha256===h))}
function currentTitle(){project.title=$("projectTitle").value.trim()||"Spatial research"}
function renderOptions(id,role){const select=$(id),old=select.value;select.replaceChildren(new Option(tr("choose"),""));for(const s of project.sources.filter(s=>s.role===role&&sourceBound(s)))select.append(new Option(s.name+" · "+s.features,s.sha256));select.value=[...select.options].some(o=>o.value===old)?old:""}
function suggestRoles(){
 const polygons=project.sources.filter(s=>s.role==="polygon"&&sourceBound(s));
 const points=project.sources.filter(s=>s.role==="point"&&sourceBound(s));
 if(polygons.length===2&&!$("polyA").value&&!$("polyB").value){$("polyA").value=polygons[0].sha256;$("polyB").value=polygons[1].sha256}
 if(points.length===1&&!$("pointA").value)$("pointA").value=points[0].sha256;
 if(polygons.length===1&&!$("pointB").value)$("pointB").value=polygons[0].sha256;
 updateTasks();
}
function updateTasks(){const a=$("polyA").value,b=$("polyB").value,p=$("pointA").value,q=$("pointB").value;$("launchPolygon").disabled=busy||!a||!b||a===b;$("launchPoint").disabled=busy||!p||!q}
function render(){
 document.documentElement.lang=lang;$("lang").value=lang;for(const n of document.querySelectorAll("[data-t]"))n.textContent=tr(n.dataset.t);
 const inv=$("inventory");inv.replaceChildren();
 if(!project.sources.length)inv.append(el("p",tr("empty"),"p-empty"));
 for(const s of project.sources){
  const card=el("article",null,"source-card");card.dataset.sha=s.sha256;
  const top=el("div",null,"source-top"),name=el("strong",s.name),flag=el("span",tr(sourceBound(s)?"ready":"waiting"),"p-pill"+(sourceBound(s)?"":" waiting"));
  top.append(name,flag);card.append(top,el("small",(s.role==="point"?tr("pointRole"):tr("polyRole"))+" · "+s.layer+" · "+s.crs+" · "+s.features+" "+tr("features")+" ("+s.valid+" "+tr("valid")+", "+s.invalid+" "+tr("invalid")+")"));
  const d=el("details"),sum=el("summary",tr("details"));d.append(sum,el("code",s.sha256),el("small",s.size+" B · "+s.crs_source));card.append(d);
  const remove=el("button",tr("remove"));remove.disabled=busy;remove.onclick=()=>{if(!confirm(tr("confirmRemove")))return;files.delete(s.sha256);sourceHealth.delete(s.sha256);for(const r of project.runs)if(r.experiment&&r.sources.includes(s.sha256))verified.delete(r.experiment.sha256);for(const [w,r] of launches)if(r.sources.includes(s.sha256))launches.delete(w);project.sources=project.sources.filter(x=>x.sha256!==s.sha256);changed=true;render()};top.append(remove);
  if(healthMode&&sourceHealth.has(s.sha256))card.append(DataHealth.card(sourceHealth.get(s.sha256),lang,field=>checkId(s,field)));
  inv.append(card);
 }
 if(healthMode){
  DataHealth.failures($("healthFailures"),[...healthFailures],lang,k=>{healthFailures.delete(k);render();status(healthStatus())});
  $("healthHistory").hidden=!healthFailures.size;
  $("healthHistoryTitle").textContent=lang==="zh-CN"?"未导入记录（"+healthFailures.size+"）":"Not imported ("+healthFailures.size+")";
  DataHealth.overview($("healthOverview"),[...sourceHealth.values()],lang);
 }
 for(const [id,role] of [["polyA","polygon"],["polyB","polygon"],["pointA","point"],["pointB","polygon"]])renderOptions(id,role);
 updateTasks();
 const runs=$("runs");runs.replaceChildren();
 if(!project.runs.length)runs.append(el("p",tr("noRuns"),"p-empty"));
 for(const r of project.runs){
  const row=el("article",null,"run-row"),info=el("div"),title=el("strong",tr(r.task)),keys=r.task==="polygon"?[["cases","caseCount"],["candidate_pairs","candidateCount"],["no_candidate","noCandidate"]]:[["points","pointCount"],["eligible","eligible"],["review","review"],["unmatched","unmatched"],["invalid","invalid"]];
  row.dataset.result=r.result_sha256;info.append(title,el("p",r.sources.map(h=>project.sources.find(s=>s.sha256===h)?.name||h.slice(0,12)+"…").join(" → "),"p-small"),el("p",keys.map(([k,t])=>tr(t)+" "+r.counts[k]).join(" · ")));
  if(r.experiment){
   const ex=r.experiment,cfg=ex.review_project.config,noteCount=Object.values(ex.review_project.review_notes).filter(v=>v.trim()).length;
   info.append(el("p",tr("radius")+" "+cfg.radius_m+" m / "+tr(cfg.point_semantics)+" / "+tr("notes")+" "+noteCount,"p-small"));
   const replay=el("button",tr("replay"),"primary");replay.dataset.replay=ex.sha256;replay.disabled=!boundRun(r)||busy;replay.title=!boundRun(r)?tr("exact"):"";replay.onclick=()=>launch("point",r);row.append(info,replay);
  }else{info.append(el("small",tr("referenceOnly"),"p-small"));row.append(info)}
  row.append(el("span",tr(r.experiment&&boundRun(r)&&verified.has(r.experiment.sha256)?"replayed":boundRun(r)?"recorded":"historical"),"p-pill"+(boundRun(r)?"":" waiting")));
  const d=el("details"),summary=el("summary",tr("details"));d.append(summary,el("p",tr("sourceHash")),el("code",r.sources.join(" / ")),el("p",tr("method")),el("code",r.method_sha256),el("p",tr("resultHash")),el("code",r.result_sha256));if(r.experiment){
   const ex=r.experiment;d.append(el("p",tr("software")),el("code",JSON.stringify(ex.runtime)),el("p",tr("notes")));
   for(const [k,v] of Object.entries(ex.review_project.review_notes)){if(v.trim())d.append(el("p",k+" : "+v,"p-note"))}
   if(!Object.values(ex.review_project.review_notes).some(v=>v.trim()))d.append(el("small",tr("noNotes")));
  }
  row.append(d);runs.append(row);
 }
 renderCompare();
 $("saveManifest").disabled=$("openManifest").disabled=$("sourceFiles").disabled=$("newProject").disabled=busy;
}
$("lang").onchange=()=>{lang=$("lang").value;localStorage.setItem("gis-copilot-language",lang);render();if(healthMode)status(healthStatus())};
$("projectTitle").oninput=()=>{currentTitle();changed=true};
for(const id of ["polyA","polyB","pointA","pointB"])$(id).onchange=updateTasks;
$("sourceFiles").onchange=async e=>{
 const incoming=[...e.target.files];e.target.value="";if(!incoming.length||busy)return;if(healthMode&&incoming.length>12){status(lang==="zh-CN"?"每次最多选择12份数据。":"Choose at most 12 files at a time.",true);return}busy=true;render();status(tr("working"));const results=[];
 for(const f of incoming){
  try{
   if(!f.size||f.size>16*1024*1024)throw Error(tr("tooLarge"));
   const sha=await hash(f),prior=project.sources.find(s=>s.sha256===sha);
   if(prior&&files.has(sha)){healthFailures.delete(f.name);results.push(f.name+": "+tr("already"));continue}
   if(!prior&&(project.sources.length>=12||project.sources.reduce((n,s)=>n+s.size,0)+f.size>48*1024*1024))throw Error(tr("tooLarge"));
   if(!prior&&project.sources.some(s=>s.name===f.name))throw Error(tr("sourceChanged"));
   const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer());
   let profile,checkedHealth;
   if(healthMode){
    const checked=await call("source-health",{name:f.name,text});
    if(checked.sha256!==sha||checked.size!==f.size)throw Error(tr("sourceMismatch"));
    if(!checked.source){healthFailures.set(f.name,checked);results.push(f.name+": "+(lang==="zh-CN"?"已阻断":"Blocked"));continue}
    profile=checked.source;checkedHealth=checked;
   }else profile=await call("project-source-preflight",{name:f.name,text});
   if(profile.sha256!==sha||profile.size!==f.size)throw Error(tr("sourceMismatch"));
   if(prior&&Object.keys(prior).some(k=>k!=="name"&&prior[k]!==profile[k]))throw Error(tr("sourceMismatch"));
   if(!prior)project.sources.push(profile);
   files.set(sha,f);if(checkedHealth){sourceHealth.set(sha,checkedHealth);healthFailures.delete(f.name)}changed=true;results.push(f.name+": "+tr("added"));
  }catch(error){
   if(healthMode)healthFailures.set(f.name,{name:f.name,message:error.message,issues:[{level:"block",code:"file_rejected"}]});
   results.push(f.name+": "+error.message)
  }
 }
 busy=false;render();suggestRoles();status(healthMode?healthStatus():results.join(" | "));
};
function healthStatus(){
 const n=files.size,failed=healthFailures.size;
 return lang==="zh-CN"?n+" 个已绑定 · "+failed+" 条未导入记录":n+" bound · "+failed+" not imported";
}
async function checkId(s,field){
 if(busy||!healthMode||!files.has(s.sha256))return;
 const f=files.get(s.sha256),projectId=project.project_id;busy=true;status(tr("working"));
 try{
  const result=await call("source-health",{name:f.name,text:new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer()),id_field:field});
  if(projectId!==project.project_id||files.get(s.sha256)!==f||!result.source||result.sha256!==s.sha256||Object.keys(s).some(k=>k!=="name"&&result.source[k]!==s[k]))throw Error(tr("sourceMismatch"));
  sourceHealth.set(s.sha256,result);status(lang==="zh-CN"?"已检查指定 ID 字段。":"Declared ID property checked.");
 }catch(e){status(e.message,true)}
 finally{busy=false;render()}
}
$("saveManifest").onclick=async()=>{
 if(busy)return;busy=true;render();try{currentTitle();const sealed=await call("project-manifest-seal",project);const a=el("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(sealed)],{type:"application/json"}));a.download="gis-workbench-project.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);changed=false;status(tr("sealed"))}catch(e){status(e.message,true)}finally{busy=false;render()}
};
$("openManifest").onchange=async e=>{
 const f=e.target.files[0];e.target.value="";if(!f||busy)return;if(changed&&!confirm(tr("confirmOpen")))return;busy=true;render();
 try{if(f.size>2*1024*1024)throw Error(tr("tooLarge"));const v=await call("project-manifest-open",{text:await f.text()});delete v.sha256;project=v;files.clear();sourceHealth.clear();healthFailures.clear();launches.clear();verified.clear();compareChoice=[];$("projectTitle").value=project.title;changed=false;status(tr("opened"))}catch(e){status(e.message,true)}finally{busy=false;render()}
};
$("newProject").onclick=()=>{if((project.sources.length||project.runs.length)&&!confirm(tr("confirmNew")))return;project=initial();files.clear();sourceHealth.clear();healthFailures.clear();launches.clear();verified.clear();compareChoice=[];$("projectTitle").value=project.title;changed=false;status("");status("",false,"taskStatus");render()};
function launch(task,saved=null){
 const refs=saved?saved.sources:task==="polygon"?[$("polyA").value,$("polyB").value]:[$("pointA").value,$("pointB").value];
 if(refs.some(s=>!files.has(s))||refs[0]===refs[1])return;
 // Task route is fixed, same-origin and explicitly opened by the user.
 const child=window.open(task==="polygon"?"/generic?project=1":"/point-review?guided=1&project=1","_blank");
 if(!child){status(tr("blocked"),true,"taskStatus");return}

 const nonce=random();launches.set(child,{task,nonce,project:project.project_id,sources:refs,experiment:saved?.experiment||null});
 status(tr(saved?"replayPending":"popup"),false,"taskStatus");
}
$("launchPolygon").onclick=()=>launch("polygon");$("launchPoint").onclick=()=>launch("point");
function sameRun(a,b){return a.task===b.task&&a.result_sha256===b.result_sha256&&JSON.stringify(a.sources)===JSON.stringify(b.sources)&&(a.experiment?.sha256||null)===(b.experiment?.sha256||null)}
function live(link){return link.project===project.project_id&&link.sources.every(s=>files.has(s)&&project.sources.some(row=>row.sha256===s))}
window.addEventListener("message",async e=>{
 if(e.origin!==location.origin||!e.source||!launches.has(e.source))return;
 const link=launches.get(e.source),m=e.data;if(!m||typeof m!=="object")return;
 if(m.type==="gis-project-ready"){
  if(!live(link))return;
  e.source.postMessage({type:"gis-project-sources",nonce:link.nonce,task:link.task,project:link.project,refs:link.sources,files:link.sources.map(s=>files.get(s)),experiment:link.experiment},location.origin);return
 }
 if(m.nonce!==link.nonce)return;
 if(m.type==="gis-project-replay-failed"&&link.experiment){status(tr("replayFailed")+String(m.message),true,"taskStatus");return}
 if(m.type==="gis-project-replayed"&&link.experiment){
  if(live(link)&&m.experiment_sha256===link.experiment.sha256&&m.result_sha256===link.experiment.review_project.audit_sha256&&project.runs.some(r=>r.experiment?.sha256===m.experiment_sha256)){
   verified.add(m.experiment_sha256);status(tr("replayed"),false,"taskStatus");render();
  }else status(tr("wrong"),true,"taskStatus");
  return
 }
 if(m.type!=="gis-project-record")return;
 let ok=false,message=tr("wrong");
 try{
  const r=m.run;if(!live(link)||r.task!==link.task||JSON.stringify(r.sources)!==JSON.stringify(link.sources))throw Error(message);
  if(project.runs.length>=24)throw Error(tr("runLimit"));
  if(project.runs.some(x=>sameRun(x,r))){ok=true;message=tr("alreadyRun")}
  else{
   const candidate={...project,runs:[...project.runs,r]};await call("project-manifest-seal",candidate);
   // Re-check after async validation so a removed source or new project cannot receive it.
   if(!live(link)||!launches.has(e.source)||candidate.project_id!==project.project_id||project.runs.length>=24)throw Error(tr("wrong"));
   if(!project.runs.some(x=>sameRun(x,r)))project.runs.push(r);
   changed=true;render();message=tr("record");ok=true;
  }
 }catch(err){message=err.message||message}
 status(message,!ok,"taskStatus");e.source.postMessage({type:"gis-project-ack",nonce:link.nonce,ok,message},location.origin)
});
window.addEventListener("beforeunload",e=>{if(changed)e.preventDefault()});
render();

function compatible(a,b){return !!a?.experiment&&!!b?.experiment&&a!==b&&JSON.stringify(a.sources)===JSON.stringify(b.sources)&&a.experiment.categories.length===b.experiment.categories.length&&JSON.stringify(a.experiment.runtime)===JSON.stringify(b.experiment.runtime)}
function noteChanges(a,b){return [...new Set([...Object.keys(a),...Object.keys(b)])].filter(k=>(a[k]||"")!==(b[k]||"")).sort()}
function runLabel(r){const cfg=r.experiment.review_project.config;return "#"+(project.runs.indexOf(r)+1)+" \u00b7 "+tr("radius")+" "+cfg.radius_m+" m \u00b7 "+tr(cfg.point_semantics)}
function renderCompare(){
 const box=$("comparisonResults");if(!box)return;box.replaceChildren();
 const rows=project.runs.filter(r=>r.experiment);let a=rows.find(r=>r.experiment.sha256===compareChoice[0]),b=rows.find(r=>r.experiment.sha256===compareChoice[1]);
 if(!compatible(a,b)){b=[...rows].reverse().find(x=>rows.some(y=>compatible(x,y)));a=b&&[...rows].reverse().find(x=>compatible(x,b))}
 if(!compatible(a,b)){box.append(el("p",tr("compareEmpty"),"p-empty"));return}
 compareChoice=[a.experiment.sha256,b.experiment.sha256];
 const selector=el("div",null,"p-compare-selects");
 for(const [index,current] of [[0,a],[1,b]]){
  const title=el("label",tr(index?"after":"before")),sel=el("select");sel.id=index?"compareAfter":"compareBefore";
  for(const r of rows.filter(x=>x===current||rows.some(y=>compatible(x,y))))sel.append(new Option(runLabel(r),r.experiment.sha256));
  sel.value=current.experiment.sha256;
  sel.onchange=()=>{compareChoice[index]=sel.value;const chosen=rows.find(r=>r.experiment.sha256===sel.value),other=rows.find(r=>r.experiment.sha256===compareChoice[1-index]);if(!compatible(chosen,other))compareChoice[1-index]=rows.find(r=>compatible(chosen,r)).experiment.sha256;renderCompare()};title.append(sel);selector.append(title);
 }
 box.append(selector,el("p",tr("sameInput")+" \u00b7 "+tr(boundRun(a)&&boundRun(b)&&compareChoice.every(h=>verified.has(h))?"verifiedCompare":"unverifiedCompare"),"p-small"));
 const ac=a.experiment.categories,bc=b.experiment.categories,changedKeys=[],changes={};
 for(let i=0;i<ac.length;i++)if(ac[i]!==bc[i]){const k=ac[i]+bc[i];changes[k]=(changes[k]||0)+1;changedKeys.push("point-"+String(i+1).padStart(6,"0"))}
 const kpi=el("div",null,"p-compare-kpi"),left=el("div"),right=el("div");
 left.append(el("strong",String(changedKeys.length)+" / "+ac.length),el("small",tr("changedCategory")));
 const ar=a.experiment.review_project,br=b.experiment.review_project;
 const noteKeys=noteChanges(ar.review_notes,br.review_notes);
 right.append(el("strong",[ar,br].map(r=>Object.values(r.review_notes).filter(v=>v.trim()).length).join(" \u2192 ")),el("small",tr("notes")));
 right.append(el("small",(lang==="zh-CN"?"\u5907\u6ce8\u53d8\u5316\uff1a":"Notes changed: ")+noteKeys.length));
 kpi.append(left,right);box.append(kpi);
 const delta=el("div",null,"p-delta");
 const labels={E:"eligible",R:"review",U:"unmatched",I:"invalid"};
 const format=(k,v)=>v===null?tr("automatic"):k==="point_semantics"?tr(v):String(v);
 const config=Object.keys(ar.config).filter(k=>ar.config[k]!==br.config[k]);for(const k of config)delta.append(el("p",tr(k)+": "+format(k,ar.config[k])+" \u2192 "+format(k,br.config[k])));
 if(!config.length)delta.append(el("p",tr("noParam")));
 for(const [k,n] of Object.entries(changes))delta.append(el("p",tr(labels[k[0]])+" \u2192 "+tr(labels[k[1]])+": "+n));
 if(!changedKeys.length)delta.append(el("p",tr("noChange")));
 box.append(delta,el("small",tr("noteWarning"),"p-small"));
 if(noteKeys.length){
  const n=el("details");n.append(el("summary",lang==="zh-CN"?"\u67e5\u770b\u5907\u6ce8\u53d8\u5316\uff08\u524d100\u9879\uff09":"Inspect changed notes (first 100)"));
  for(const key of noteKeys.slice(0,100)){const item=el("div",null,"p-note");item.append(el("strong",key),el("p",tr("before")+": "+(ar.review_notes[key]||"-")),el("p",tr("after")+": "+(br.review_notes[key]||"-")));n.append(item)}
  box.append(n);
 }
 if(changedKeys.length){const d=el("details");d.append(el("summary",tr("showChanged")),el("code",changedKeys.slice(0,100).join(" \u00b7 ")));box.append(d)}
}
