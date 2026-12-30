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
let lang=localStorage.getItem("gis-copilot-language")==="zh-CN"?"zh-CN":"en",busy=false;
const tr=k=>words[k]?.[lang==="zh-CN"?1:0]||k;
const el=(tag,text,cls)=>{const a=document.createElement(tag);if(text!=null)a.textContent=text;if(cls)a.className=cls;return a};
const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
const initial=()=>({schema:"gis-workbench/1",project_id:random(),title:"Spatial research",sources:[],runs:[]});
let project=initial(),files=new Map(),launches=new Map(),changed=false;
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
  const remove=el("button",tr("remove"));remove.disabled=busy;remove.onclick=()=>{if(!confirm(tr("confirmRemove")))return;files.delete(s.sha256);for(const [w,r] of launches)if(r.sources.includes(s.sha256))launches.delete(w);project.sources=project.sources.filter(x=>x.sha256!==s.sha256);changed=true;render()};top.append(remove);inv.append(card);
 }
 for(const [id,role] of [["polyA","polygon"],["polyB","polygon"],["pointA","point"],["pointB","polygon"]])renderOptions(id,role);
 updateTasks();
 const runs=$("runs");runs.replaceChildren();
 if(!project.runs.length)runs.append(el("p",tr("noRuns"),"p-empty"));
 for(const r of project.runs){
  const row=el("article",null,"run-row"),info=el("div"),title=el("strong",tr(r.task)),keys=r.task==="polygon"?[["cases","caseCount"],["candidate_pairs","candidateCount"],["no_candidate","noCandidate"]]:[["points","pointCount"],["eligible","eligible"],["review","review"],["unmatched","unmatched"],["invalid","invalid"]];
  row.dataset.result=r.result_sha256;info.append(title,el("p",r.sources.map(h=>project.sources.find(s=>s.sha256===h)?.name||h.slice(0,12)+"…").join(" → "),"p-small"),el("p",keys.map(([k,t])=>tr(t)+" "+r.counts[k]).join(" · ")));
  row.append(info,el("span",tr(boundRun(r)?"recorded":"historical"),"p-pill"+(boundRun(r)?"":" waiting")));
  const d=el("details"),summary=el("summary",tr("details"));d.append(summary,el("p",tr("sourceHash")),el("code",r.sources.join(" / ")),el("p",tr("method")),el("code",r.method_sha256),el("p",tr("resultHash")),el("code",r.result_sha256));row.append(d);runs.append(row);
 }
 $("saveManifest").disabled=$("openManifest").disabled=$("sourceFiles").disabled=$("newProject").disabled=busy;
}
$("lang").onchange=()=>{lang=$("lang").value;localStorage.setItem("gis-copilot-language",lang);render()};
$("projectTitle").oninput=()=>{currentTitle();changed=true};
for(const id of ["polyA","polyB","pointA","pointB"])$(id).onchange=updateTasks;
$("sourceFiles").onchange=async e=>{
 const incoming=[...e.target.files];e.target.value="";if(!incoming.length||busy)return;busy=true;render();status(tr("working"));const results=[];
 for(const f of incoming){
  try{
   if(!f.size||f.size>16*1024*1024)throw Error(tr("tooLarge"));
   const sha=await hash(f),prior=project.sources.find(s=>s.sha256===sha);
   if(prior&&files.has(sha)){results.push(f.name+": "+tr("already"));continue}
   if(!prior&&(project.sources.length>=12||project.sources.reduce((n,s)=>n+s.size,0)+f.size>48*1024*1024))throw Error(tr("tooLarge"));
   if(!prior&&project.sources.some(s=>s.name===f.name))throw Error(tr("sourceChanged"));
   const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer());
   const profile=await call("project-source-preflight",{name:f.name,text});
   if(profile.sha256!==sha||profile.size!==f.size)throw Error(tr("sourceMismatch"));
   if(prior&&Object.keys(prior).some(k=>k!=="name"&&prior[k]!==profile[k]))throw Error(tr("sourceMismatch"));
   if(!prior)project.sources.push(profile);
   files.set(sha,f);changed=true;results.push(f.name+": "+tr("added"));
  }catch(error){results.push(f.name+": "+error.message)}
 }
 busy=false;render();suggestRoles();status(results.join(" | "));
};
$("saveManifest").onclick=async()=>{
 if(busy)return;busy=true;render();try{currentTitle();const sealed=await call("project-manifest-seal",project);const a=el("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(sealed,null,2)],{type:"application/json"}));a.download="gis-workbench-project.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);changed=false;status(tr("sealed"))}catch(e){status(e.message,true)}finally{busy=false;render()}
};
$("openManifest").onchange=async e=>{
 const f=e.target.files[0];e.target.value="";if(!f||busy)return;if(changed&&!confirm(tr("confirmOpen")))return;busy=true;render();
 try{if(f.size>256*1024)throw Error(tr("tooLarge"));const v=await call("project-manifest-open",{text:await f.text()});delete v.sha256;project=v;files.clear();launches.clear();$("projectTitle").value=project.title;changed=false;status(tr("opened"))}catch(e){status(e.message,true)}finally{busy=false;render()}
};
$("newProject").onclick=()=>{if((project.sources.length||project.runs.length)&&!confirm(tr("confirmNew")))return;project=initial();files.clear();launches.clear();$("projectTitle").value=project.title;changed=false;status("");status("",false,"taskStatus");render()};
function launch(task){
 const refs=task==="polygon"?[$("polyA").value,$("polyB").value]:[$("pointA").value,$("pointB").value];
 if(refs.some(s=>!files.has(s))||refs[0]===refs[1])return;
 // Task route is fixed, same-origin and explicitly opened by the user.
 const child=window.open(task==="polygon"?"/generic?project=1":"/point-review?guided=1&project=1","_blank");
 if(!child){status(tr("blocked"),true,"taskStatus");return}
 if(task==="polygon")for(const [w,r] of launches)if(r.task==="polygon")launches.delete(w);
 const nonce=random();launches.set(child,{task,nonce,project:project.project_id,sources:refs});
 status(tr("popup"),false,"taskStatus");
}
$("launchPolygon").onclick=()=>launch("polygon");$("launchPoint").onclick=()=>launch("point");
function live(link){return link.project===project.project_id&&link.sources.every(s=>files.has(s)&&project.sources.some(row=>row.sha256===s))}
window.addEventListener("message",async e=>{
 if(e.origin!==location.origin||!e.source||!launches.has(e.source))return;
 const link=launches.get(e.source),m=e.data;if(!m||typeof m!=="object")return;
 if(m.type==="gis-project-ready"){
  if(!live(link))return;
  e.source.postMessage({type:"gis-project-sources",nonce:link.nonce,task:link.task,project:link.project,refs:link.sources,files:link.sources.map(s=>files.get(s))},location.origin);return
 }
 if(m.type!=="gis-project-record"||m.nonce!==link.nonce)return;
 let ok=false,message=tr("wrong");
 try{
  const r=m.run;if(!live(link)||r.task!==link.task||JSON.stringify(r.sources)!==JSON.stringify(link.sources))throw Error(message);
  if(project.runs.length>=24)throw Error(tr("runLimit"));
  if(project.runs.some(x=>x.task===r.task&&x.result_sha256===r.result_sha256&&JSON.stringify(x.sources)===JSON.stringify(r.sources))){ok=true;message=tr("alreadyRun")}
  else{
   const candidate={...project,runs:[...project.runs,r]};await call("project-manifest-seal",candidate);
   // Re-check after async validation so a removed source or new project cannot receive it.
   if(!live(link)||!launches.has(e.source)||candidate.project_id!==project.project_id||project.runs.length>=24)throw Error(tr("wrong"));
   if(!project.runs.some(x=>x.task===r.task&&x.result_sha256===r.result_sha256&&JSON.stringify(x.sources)===JSON.stringify(r.sources)))project.runs.push(r);
   changed=true;render();message=tr("record");ok=true;
  }
 }catch(err){message=err.message||message}
 status(message,!ok,"taskStatus");e.source.postMessage({type:"gis-project-ack",nonce:link.nonce,ok,message},location.origin)
});
window.addEventListener("beforeunload",e=>{if(changed)e.preventDefault()});
render();
