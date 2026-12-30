/* Guided research status and one-click delivery; reuses existing connected experiment. */
"use strict";
(()=>{
const q=id=>document.getElementById(id);
const guided=new URLSearchParams(location.search).get("cross-scale")==="1";
const strings={
title:["Research workflow · multiscale spatial redistribution","科研工作流 · 多尺度空间分配"],
hint:["Use original fine CSV/ZIP, optional coarse CSV/ZIP and native GeoTIFF. Compare methods and export evidence; no independent truth or missing-cell prediction.","输入原始细格及可选粗格 CSV/ZIP、原生 GeoTIFF。对比方法并导出证据，不代表独立真值或缺失格预测。"],
step1:["1 · Reconstruct fine grid","1 · 重建细格"],step2:["2 · Confirm scope and weights","2 · 确认口径和权重"],step3:["3 · Compare methods","3 · 对比方法"],step4:["4 · Export reproducibility bundle","4 · 导出复现包"],
pending:["Waiting","等待"],ready:["Ready","就绪"],done:["Computed","已计算"],confirmed:["Confirmed","已确认"],running:["Running","运行中"],blocked:["Blocked","已阻止"],stale:["Recompute","需重算"],
download:["Download research bundle (.zip)","下载科研复现包 (.zip)"],share:["Includes derived geometries and observations. Review before sharing. Original data files remain separate.","包含衍生几何及观测数据，分享前请审查；原始数据另行保存。"],
bundleReady:["One archive: project + evidence + derived files + manifest + instructions.","一个压缩包：项目、证据、衍生文件、指纹清单和复现说明。"]
};
function t(k){return strings[k][document.documentElement.lang==="zh-CN"?1:0]}
function sync(s){
  const host=q("researchWorkflow");host.hidden=!guided;if(guided)q("crossGuideHint").hidden=true;q("csBundleDelivery").hidden=!guided&&!s.current;
  document.querySelectorAll("[data-rw]").forEach(el=>el.textContent=t(el.dataset.rw));
  const states=[s.fine?"done":"pending",s.current?"confirmed":s.blocked?"blocked":s.ready?"ready":"pending",s.current?"done":s.busy?"running":s.stale?"stale":s.blocked?"blocked":"pending",s.bundle?"ready":"pending"];
  for(let i=0;i<states.length;i++){let el=q("rwState"+(i+1));el.textContent=t(states[i]);el.dataset.state=states[i]}
  q("csBundle").disabled=!s.bundle;
  q("csBundleStatus").textContent=s.error|| (s.bundle?t("bundleReady"):"");
}
window.ResearchWorkflowSync=sync;
q("csBundle").onclick=()=>{
  const current=window.CrossScaleProjectEvidence?.();
  if(!current?.research_bundle_base64||q("csBundle").disabled)return;
  const bytes=Uint8Array.from(atob(current.research_bundle_base64),c=>c.charCodeAt(0));
  const a=document.createElement("a"),url=URL.createObjectURL(new Blob([bytes],{type:"application/zip"}));
  a.href=url;a.download="gis-research-bundle.zip";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
};
window.CrossScaleSync?.();
})();
