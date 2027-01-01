"use strict";
// This bridge activates only for explicitly opened project task routes.
if(new URLSearchParams(location.search).get("project")==="1" && window.opener){
 const origin=location.origin,home=window.opener,task=location.pathname==="/generic"?"polygon":"point";
 let bound=null,attempted=false,lastState=null,pendingRecord=false;
 const bar=document.createElement("section"),label=document.createElement("span"),controls=document.createElement("div"),button=document.createElement("button"),back=document.createElement("button"),message=document.createElement("span");
 bar.className="project-link-bar";bar.setAttribute("role","region");bar.append(label,controls);controls.append(back,button,message);back.type="button";back.id="returnToProject";back.onclick=()=>{if(!home.closed)home.focus()};
 button.type="button";button.id="recordProjectRun";button.disabled=true;message.setAttribute("role","status");message.setAttribute("aria-live","polite");message.id="projectLinkStatus";
 const t=(en,zh)=>document.documentElement.lang==="zh-CN"?zh:en;
 function localize(){label.textContent=t("Linked project · original selected sources · download full evidence here","关联项目 · 原始所选图层 · 请在此下载完整证据");button.textContent=task==="point"?t("Record result + notes \u2197","\u8bb0\u5f55\u7ed3\u679c\u548c\u5907\u6ce8 \u2197"):t("Record current result ↗","记录当前结果 ↗");back.textContent=t("Return to project","返回项目");bar.setAttribute("aria-label",t("Linked research project","关联科研项目"))}
 function syncStatus(force=false){
  if(!bound||!window.projectLinkedState)return;
  const state=window.projectLinkedState();
  if(!force&&state===lastState)return;
  lastState=state;
  message.textContent=state==="complete"?t("Analysis complete · record result","分析完成 · 可记录结果"):state==="stale"?t("Result historical; rerun before recording","历史结果；重新运行后记录"):t("Sources ready; run the check.","源已就绪，请运行检查。");
  button.disabled=pendingRecord||state!=="complete";
 }
 document.querySelector("header").after(bar);localize();
 new MutationObserver(()=>{localize();syncStatus(true)}).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
 const stateMessage=document.querySelector("#message,#status");
 if(stateMessage)new MutationObserver(()=>syncStatus()).observe(stateMessage,{childList:true,subtree:true,characterData:true});
 message.textContent=t("Waiting for project sources…","等待项目源文件…");
 window.addEventListener("message",async e=>{
   if(e.origin!==origin||e.source!==home)return;
   const m=e.data;if(!m||typeof m!=="object")return;
   if(m.type==="gis-project-ack"&&bound&&m.nonce===bound.nonce){pendingRecord=false;message.textContent=m.message;button.disabled=window.projectLinkedState?.()!=="complete";return}
   if(m.type!=="gis-project-sources"||attempted||m.task!==task||!Array.isArray(m.files)||m.files.length!==2||!m.files.every(f=>f instanceof File)||!Array.isArray(m.refs)||m.refs.length!==2)return;
   attempted=true;
   try{
     if(m.experiment){
       if(task!=="point")throw Error("Unsupported replay task");
       const verified=await window.projectLinkedRestore(m.files,m.experiment,m.refs);
       bound={nonce:m.nonce,project:m.project,refs:m.refs};
       message.textContent=t("Recomputed result matches; saved notes restored.","\u91cd\u7b97\u7ed3\u679c\u4e00\u81f4\uff1b\u5df2\u6062\u590d\u8be5\u6b21\u5907\u6ce8\u3002");
       home.postMessage({type:"gis-project-replayed",nonce:m.nonce,...verified},origin);
     }else{
       await window.projectLinkedImport(m.files);bound={nonce:m.nonce,project:m.project,refs:m.refs};
       message.textContent=t("Sources ready; run the check.","\u6e90\u5df2\u5c31\u7eea\uff0c\u8bf7\u8fd0\u884c\u68c0\u67e5\u3002");
     }
     lastState=window.projectLinkedState?.();button.disabled=lastState!=="complete"
   }
   catch(error){message.textContent=error.message;if(m.experiment)home.postMessage({type:"gis-project-replay-failed",nonce:m.nonce,message:error.message},origin)}
 });
 button.onclick=async()=>{
   if(!bound||button.disabled||home.closed)return;
   pendingRecord=true;button.disabled=true;message.textContent=t("Checking current binding…","检查当前绑定…");
   try{const run=await window.projectLinkedReference(bound.refs);home.postMessage({type:"gis-project-record",nonce:bound.nonce,run},origin);
       // The parent may have closed/replaced the project: no silent success.
       setTimeout(()=>{if(pendingRecord){pendingRecord=false;button.disabled=window.projectLinkedState?.()!=="complete";message.textContent=t("No project acknowledgement; result not confirmed recorded.","项目未确认，不能认定已记录。")}},5000)}
   catch(error){pendingRecord=false;message.textContent=error.message;button.disabled=window.projectLinkedState?.()!=="complete"}
 };
 home.postMessage({type:"gis-project-ready"},origin);
}
