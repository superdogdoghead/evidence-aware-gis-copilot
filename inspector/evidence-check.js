"use strict";
const $=id=>document.getElementById(id);
const words={
 home:["← All tools","← 全部工具"],language:["Language","语言"],eyebrow:["RESEARCH HANDOFF · LOCAL ONLY","科研交接 · 仅本地"],
 title:["Check received evidence.","检查收到的证据。"],lead:["Before using a colleague’s results, check the package and identify the originals needed to reproduce it.","使用同事的结果前，检查证据包，并确认复现所需的原件。"],
 choose:["Choose a Copilot ZIP or JSON","选择 Copilot ZIP 或 JSON"],check:["Check evidence →","检查证据 →"],
 local:["Local check only · no extraction, archive scripts, external requests or original-file upload.","仅本地检查 · 不解压至磁盘、不运行归档脚本、不外部联网、不上传原件。"],
 supported:["Supported formats & limits","支持格式与限制"],formatText:["Polygon review ZIP (with or without QGIS project), controlled research ZIP, linked research chain ZIP; polygon project, point/area review project, workbench manifest, point experiment and version report JSON. Current /1 schemas only. ZIP ≤64 MiB, JSON ≤32 MiB; bounded expanded members.","面复核 ZIP（含或不含 QGIS 项目）、受控科研 ZIP、连贯科研链 ZIP；面复核项目、点面／面积复核项目、工作台清单、点面实验、版本报告 JSON。仅支持现有 /1 格式。ZIP ≤64 MiB，JSON ≤32 MiB；限制展开后大小。"],
 consistent:["Internal checks passed","内部一致性检查通过"],identity:["Recorded evidence identity","记录的证据指纹"],notReplay:["Originals not replayed","尚未使用原件重算"],
 limits:["Hashes detect byte inconsistencies, not authenticity, source licensing, malware safety, or scientific truth. Derived observations and notes may be sensitive. GeoPackage/QGIS files are hash-checked only.","哈希仅检测字节不一致，不认证真实性、授权、恶意内容安全或科研结论。派生观测与备注可能敏感。GeoPackage／QGIS 文件仅核对哈希。"],
 downloadProject:["Download verified project.json","下载已核验的 project.json"],downloadFailed:["Download stopped; recheck the package.","下载已中止，请重新核验文件。"],
 next:["Next: reproduce with original inputs","下一步：使用原件复现"],open:["Open original workflow →","打开原工作流 →"],sourceTitle:["Original input fingerprints","原始输入指纹"],
 details:["Verified checks · parameters · runtime","已核验项目 · 参数 · 运行环境"],evidenceId:["Recorded evidence SHA-256","记录的完整证据 SHA-256"],received:["Received file SHA-256 (compare with sender separately)","收到文件的 SHA-256（可与发送者另行核对）"],
 busy:["Checking locally…","正在本地检查…"],failed:["Check stopped — not verified","检查中止 · 未核验"],
 "polygon-review-bundle/1":["Polygon review evidence ZIP","面复核证据 ZIP"],"research-workflow-bundle/1":["Controlled research ZIP","受控科研 ZIP"],"research-chain-archive/1":["Linked research chain","连贯科研链"],
 "gis-workbench/1":["Research project manifest","科研项目清单"],"point-experiment-handoff/1":["Point experiment reference","点面实验记录"],"generic-project/1":["Polygon review project","面复核项目"],"gis-review-project/1":["Point / area review project","点面／面积复核项目"],"polygon-version-review/1":["Version comparison evidence","版本对照证据"],
 declaredReference:["Declared reference (not authenticated): ","声明的参照来源（未认证）："],members:["Member hashes checked","已核对成员哈希"],all_cases:["Full evidence cases","完整证据案例"],gis_cases:["Exported GIS cases","GIS 交付案例"],gis_scope:["GIS scope","GIS 范围"],qgis:["QGIS project","QGIS 项目"],
 expected:["Expected grid slots","预期格元"],published:["Published grid slots","已发布格元"],parents:["Bound parent experiments","关联父实验"],sensitivity:["Sensitivity ranges","敏感性范围"],
 runs:["Recorded runs","记录实验"],replayable_point_runs:["Point runs with replay record","含重算记录的点面实验"],points:["Recorded points","记录点数"],standalone:["Standalone component","独立组件"],
 mode:["Mode","模式"],source_mode:["Source mode","源模式"],current_cases:["Current cases","当前案例"],previous_only:["Previous-only records","仅旧版本记录"],
 all:["All","全部"],filtered:["Filtered","筛选"],yes:["Yes","是"],no:["No","否"],imported:["Imported","导入"],synthetic:["Synthetic","合成"],point:["Point","点面"],area:["Area","面积"],
 primary:["Primary source","主图层"],comparison:["Comparison source","对比图层"],polygon:["Polygon source","面图层"],fine:["Fine lattice input","细格网输入"],coarse:["Coarse reconciliation input","粗格网对账输入"],weight:["Original weight raster","权重原始栅格"],weight_A:["Weight A","权重 A"],weight_B:["Weight B","权重 B"],
 previous_primary:["Previous primary","旧主图层"],previous_comparison:["Previous comparison","旧对比图层"],current_primary:["Current primary","当前主图层"],current_comparison:["Current comparison","当前对比图层"],
 original_bytes:["Exact original-file bytes required","需要完全相同的原文件字节"],canonical_collection:["Canonical collection fingerprint, not original file bytes","规范化集合指纹，并非原文件字节"],
 member_hashes:["Member names and hashes","成员与哈希"],project_binding:["Project / evidence binding","项目及证据绑定"],csv_closure:["CSV case/pair closure","CSV 案例及关联闭合"],controlled_links:["Controlled source / stage links","受控来源及阶段关联"],parent_links:["Nested parent links","嵌套父实验关联"],scenario_interval_links:["Scenario / range links","情景及范围关联"],project_seal:["JSON seal","JSON 完整性封印"],workbench_bindings:["Run / source links","实验及来源关联"],version_counts:["Version count / note links","版本计数及备注关联"],
 polygon_candidates:["Spatial candidates are not verified real-world identities or proof of missing records.","空间候选不是已核验的真实对象身份，也不能证明记录缺失。"],
 same_source:["Same-source experiment: not independent ground truth, a heat-demand estimate, or prediction of unreported cells. Sensitivity ranges are not probability intervals.","同源实验：非独立地面真值，非热需求估计，也不预测未发表格元。敏感性范围不是概率区间。"],
 point_or_area:["Review manifest only. Point candidates are not assignments, and allocation conservation is not accuracy.","仅核验项目清单。点面候选并非自动关联，分配守恒并非准确率。"],
 version:["Previous notes are references only. Changes are record/evidence changes, not actual entity changes; unchanged is not approved.","旧备注仅供参考。变化是记录或证据变化，非实际对象变化；不变不代表已审批。"],
 polygonNext:["In polygon review open project.json (or this project JSON), reselect both exact source files and Rebind saved project. Compare the resulting snapshot identity.","在面复核中打开 project.json（或此项目 JSON），重新选择两份完全一致的源文件并重绑定，核对快照指纹。"],
 gridNext:["Extract only if you trust the sender. Preserve original fine/coarse CSV or ZIP and original GeoTIFF(s). Rebuild in Research workflow, Restore project.json or replay both weights and verify chain.json. Match the recorded result identity.","仅在信任发送者时解压。保留原始细／粗格网 CSV 或 ZIP 与 GeoTIFF。在科研工作流恢复 project.json，或重跑双权重并核验 chain.json。核对结果指纹。"],
 workbenchNext:["Open the workbench manifest, rebind exact original source bytes, then use recorded point replay where available. Fingerprint-only runs require rerunning their analysis.","打开工作台清单，重绑定精确原件，再使用已有点面重算记录；仅含指纹的实验需要重新分析。"],
 experimentNext:["This is a standalone experiment component. Request the containing workbench manifest and two exact originals from the sender before replaying.","此为独立实验组件，请向发送者索取包含它的工作台清单及两份完全相同的原件，之后才能重算。"],
 pointSynthetic:["Open the saved project in the original review workflow and verify the built-in synthetic example. No external originals are required.","在原复核工作流打开保存项目，核验内置合成示例；无需外部原件。"],
 pointNext:["In point or area review open the saved project, reselect the originals and choose Verify and reopen. This manifest uses collection fingerprints, not file-byte identity.","在点面或面积复核中打开项目，重新选择原件并验证重开。此清单使用规范化集合指纹而非文件字节。"],
 versionNext:["Recreate the exact current polygon comparison, then provide previous project, both previous originals, stable-ID declaration and this report in Compare with previous version. Verify recomputed report.","先重建完全一致的当前面复核，再在与上一版本比较中提供旧项目、两份旧原件、稳定 ID 声明及该报告，核验重算报告。"]
};
let lang=localStorage.getItem("gis-copilot-language")==="zh-CN"?"zh-CN":"en", outcome=null,error="",busy=false,generation=0;
function tr(k){return words[k]?.[lang==="zh-CN"?1:0]??String(k)}
function elem(tag,text){const e=document.createElement(tag);e.textContent=String(text);return e}
const diagnostics=[
 ["Manifest bytes/hash mismatch: ","成员字节或哈希不匹配："],
 ["Missing or unexpected archive members","归档成员缺失或多出"],
 ["Polygon project and evidence disagree","项目与证据不一致"],
 ["Polygon Markdown differs from sealed project","Markdown 与项目记录不一致"],
 ["Unsupported ZIP evidence schema/version","不支持的 ZIP 类型或版本"],
 ["Unsupported standalone JSON evidence schema/version","不支持的独立 JSON 类型或版本"],
 ["Unsafe or duplicate ZIP path","ZIP 路径不安全或重复"],
 ["Unsupported ZIP member type or encryption","不支持的 ZIP 成员类型或加密"],
 ["Uncompressed evidence exceeds local size limit","展开后的证据超出本地大小限制"],
 ["Chain parent fingerprint or parameters mismatch","科研链父实验指纹或参数不匹配"],
 ["Controlled artifact binding mismatch","受控科研文件绑定不匹配"],
 ["Experiment disagrees with run reference","实验与记录的运行引用不一致"],
 ["Duplicate JSON member","JSON 字段重复"],
 ["Evidence seal mismatch","证据完整性封印不匹配"],
 ["Malformed evidence structure or unsupported schema","证据结构损坏或格式不支持"]
];
function diagnostic(s){if(lang!=="zh-CN")return s;for(const [en,zh] of diagnostics)if(s.startsWith(en))return zh+s.slice(en.length);return "原始诊断："+s}
function display(v){return typeof v==="boolean"?tr(v?"yes":"no"):typeof v==="string"?tr(v):String(v)}
function render(){
 document.documentElement.lang=lang;$("lang").value=lang;document.querySelectorAll("[data-t]").forEach(n=>n.textContent=tr(n.dataset.t));
 $("check").disabled=busy||!$("file").files.length;$("downloadVerifiedProject").hidden=outcome?.schema!=="polygon-review-bundle/1"||!!error;$("downloadVerifiedProject").disabled=busy;$("results").hidden=!outcome||!!error;
 $("status").className=error?"error":"";$("status").textContent=busy?tr("busy"):error?tr("failed")+" · "+diagnostic(error):"";$("status").title=error;
 if(!outcome||error)return;const r=outcome;
 $("type").textContent=tr(r.schema);$("seal").textContent=r.identity_sha256.slice(0,16)+"…";$("seal").title=r.identity_sha256;
 $("stats").replaceChildren();
 const stat=(label,value)=>{const a=elem("div","");a.className="stat";a.append(elem("strong",display(value)),elem("span",tr(label)));$("stats").append(a)};
 if(r.verified_members)stat("members",r.verified_members);
 for(const k of ["all_cases","gis_cases","gis_scope","qgis","expected","published","parents","sensitivity","runs","replayable_point_runs","points","mode","source_mode","current_cases","previous_only"])if(k in r.summary)stat(k,r.summary[k]);
 $("meaning").textContent=tr(r.meaning);const ref=r.config?.agreement?.reference;$("reference").hidden=!ref;$("reference").textContent=ref?tr("declaredReference")+String(ref):"";
 const routes={polygon:["/generic","polygonNext"],grid:["/grid-support?cross-scale=1","gridNext"],workbench:["/project",r.summary.standalone?"experimentNext":"workbenchNext"],point:["/point-review",r.summary.source_mode==="synthetic"?"pointSynthetic":"pointNext"],area:["/area-allocation",r.summary.source_mode==="synthetic"?"pointSynthetic":"pointNext"],version:["/generic","versionNext"]};
 const [url,help]=routes[r.destination];$("open").href=url;$("instructions").textContent=tr(help);
 $("originals").replaceChildren();
 for(const x of r.originals){const a=elem("div","");a.className="source";a.append(elem("strong",tr(x.label)),elem("code",x.sha256),elem("small",tr(x.kind)));$("originals").append(a)}
 $("checks").replaceChildren(...r.checks.map(k=>elem("span","✓ "+tr(k))));
 $("config").hidden=!r.config;$("config").textContent=r.config?JSON.stringify(r.config,null,2):"";
 $("runtime").hidden=!r.runtime;$("runtime").textContent=r.runtime?JSON.stringify(r.runtime,null,2):"";
 $("fullSeal").textContent=r.identity_sha256;$("received").textContent=r.received_bytes_sha256;
}
$("file").onchange=()=>{generation++;outcome=null;error="";$("downloadStatus").textContent="";render()};
$("lang").onchange=()=>{lang=$("lang").value;localStorage.setItem("gis-copilot-language",lang);render()};
$("check").onclick=async()=>{
 const file=$("file").files[0];if(!file||busy)return;const id=++generation;busy=true;outcome=null;error="";$("file").disabled=true;render();
 try{
  if(file.size>64*1024*1024)throw Error(lang==="zh-CN"?"文件超过64 MiB":"File exceeds 64 MiB");
  const reply=await fetch("/api/evidence-check",{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file});
  const data=await reply.json();if(!reply.ok)throw Error(data.error||"Invalid evidence");
  if(id===generation)outcome=data;
 }catch(e){if(id===generation)error=String(e.message)}
 finally{busy=false;$("file").disabled=false;render()}
};
$("downloadVerifiedProject").onclick=async()=>{
 if(busy||error||outcome?.schema!=="polygon-review-bundle/1")return;
 const file=$("file").files[0],id=generation;if(!file)return;
 busy=true;$("file").disabled=true;$("downloadStatus").textContent="";render();
 try{
  const response=await fetch("/api/evidence-project",{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file});
  if(!response.ok)throw Error((await response.json()).error);
  const bytes=await response.blob();if(id!==generation)return;
  const href=URL.createObjectURL(bytes),a=document.createElement("a");
  a.href=href;a.download="project.json";a.click();setTimeout(()=>URL.revokeObjectURL(href),2000);
 }catch(e){if(id===generation)$("downloadStatus").textContent=tr("downloadFailed")+" · "+diagnostic(String(e.message))}
 finally{busy=false;$("file").disabled=false;render()}
};
render();
