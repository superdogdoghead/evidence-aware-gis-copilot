"use strict";
// Shared, small task navigation that preserves each page's existing locale controls.
document.addEventListener("DOMContentLoaded",()=>{
 const a=document.createElement("a");
 a.href="/grid-support"; a.className="grid-nav"; a.dataset.gridNav="";
 const header=document.querySelector("header"); if(!header)return;
 const home=document.createElement("a");home.href="/home";home.className="catalog-home";home.dataset.catalogHome="";home.target="_blank";home.rel="noopener";
 header.insertBefore(home,header.querySelector("a")||header.querySelector("label")||null);
 function localizeHome(){const zh=document.documentElement.lang==="zh-CN";home.textContent=zh?"全部功能 ↗":"All tools ↗";home.title=zh?"在新标签页打开首页；保留当前工作":"Open home in a new tab; keep current work";}
 localizeHome();new MutationObserver(localizeHome).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
 if(["/grid-support","/ancillary-area","/raster-zonal"].includes(location.pathname))return;
 const control=header.querySelector("label");
 header.insertBefore(a,control||null);
 const w=document.createElement("a");w.href="/ancillary-area";w.className="grid-nav";header.insertBefore(w,control||null); const z=document.createElement("a");z.href="/raster-zonal";z.className="grid-nav";header.insertBefore(z,control||null);
 function localize(){a.textContent=document.documentElement.lang==="zh-CN"?"统计格网重建":"Rebuild grid cells";w.textContent=document.documentElement.lang==="zh-CN"?"辅助权重插值":"Weighted interpolation";z.textContent=document.documentElement.lang==="zh-CN"?"栅格分区统计":"Raster zonal stats";}
 localize();new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
});

// Compact workspace switcher and result-first input panel. Keep all existing
// links and controls (including local bindings and locale handlers) in the DOM.
document.addEventListener("DOMContentLoaded",()=>{
 const header=document.querySelector("header");if(!header)return;
 document.body.classList.add("workspace-shell");
 const zh=()=>document.documentElement.lang==="zh-CN";
 const make=(tag,cls)=>{const e=document.createElement(tag);if(cls)e.className=cls;return e};
 const routes={
   "/generic":["Polygon QA","面要素复核"],"/point-review":["Point QA","点面复核"],"/area-allocation":["Area allocation","面积分配"],
   "/attribute-transfer":["Attribute transfer","属性迁移"],"/grid-support":["Grid research","格网科研"],"/ancillary-area":["Weighted area","加权面积"],
   "/raster-zonal":["Raster statistics","栅格统计"],"/scenario-comparison":["Method comparison","方法对照"],"/interval-diagnostics":["Interval diagnostics","区间诊断"]
 };
 const detail=make("details","workspace-menu"),sum=make("summary"),links=make("div","workspace-links");
 detail.append(sum,links);const current=make("span","workspace-current");
 const brand=header.querySelector("strong");if(brand)brand.textContent="GIS Copilot";
 // The dedicated homepage link stays in the toolbar; other routes are
 // available with one activation, using their original targets and labels.
 for(const a of [...header.querySelectorAll("a[href]")])if(!a.classList.contains("catalog-home"))links.append(a);
 const old=header.querySelector(":scope > b");if(old)old.remove();
 const home=header.querySelector(".catalog-home");if(home){home.after(current,detail)}else header.prepend(current,detail);
 const localize=()=>{const title=routes[location.pathname];current.textContent=title?title[zh()?1:0]:(zh()?"分析工作区":"Analysis workspace");sum.textContent=zh()?"切换工具":"Tools";sum.setAttribute("aria-label",zh()?"切换 GIS 工具":"Switch GIS workspace")};
 localize();new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
 document.addEventListener("keydown",e=>{if(e.key==="Escape"&&detail.open){detail.open=false;sum.focus()}});
 document.addEventListener("pointerdown",e=>{if(detail.open&&!detail.contains(e.target))detail.open=false});
 links.addEventListener("click",()=>{detail.open=false});
 // General result workflows retain full inputs when preparing / stale. Only
 // the valid result view collapses setup, with a persistent affordance.
 const results=document.querySelector("#results"),layout=document.querySelector(".layout"),aside=layout?.querySelector(":scope > aside"),intro=document.querySelector(".intro");
 if(results&&layout&&aside&&intro&&location.pathname==="/point-review"){
   const toggle=make("button","workspace-input-toggle");toggle.id="workspaceSetupToggle";toggle.type="button";toggle.hidden=true;
   const h=intro.querySelector("h1");if(h)h.after(toggle);else intro.prepend(toggle);
   const desc=make("details","workspace-intro-more"),title=make("summary");desc.append(title);
   const explanatory=[...intro.querySelectorAll(":scope > p")].filter(e=>!e.classList.contains("notice")&&!e.id.includes("Hint"));
   let had=false,open=true;
   const init=()=>{const active=!results.hidden;if(active&&!had){open=false;for(const e of explanatory)desc.append(e);intro.append(desc)}
     if(!active&&had){for(const e of explanatory){intro.insertBefore(e,desc)}desc.remove();open=true}
     had=active;document.body.classList.toggle("workspace-results",active);document.body.classList.toggle("workspace-inputs-collapsed",active&&!open);toggle.hidden=!active;toggle.setAttribute("aria-expanded",String(!active||open));toggle.textContent=zh()?(open?"收起输入":"编辑输入"):(open?"Hide inputs":"Edit inputs");title.textContent=zh()?"工作区说明":"Workspace details"};
   toggle.onclick=()=>{open=!open;init();if(open)aside.scrollIntoView({block:"start"});};
   new MutationObserver(init).observe(results,{attributes:true,attributeFilter:["hidden"]});
   new MutationObserver(init).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
   init();
 }
 // Uniform, locale-controlled native file pickers where pages did not
 // already build a picker. The actual input remains focusable and visible
 // to screen readers; browser-provided filename text is not translated.
 for(const file of document.querySelectorAll("input[type=file]")){
   if(file.closest(".picker,.file-control")||file.dataset.workspacePicker)continue;
   if(file.classList.contains("file-input-native"))continue;
   const wrap=make("span","workspace-file-picker"),button=make("span","workspace-file-button"),name=make("span","workspace-file-name");
   file.parentNode.insertBefore(wrap,file);wrap.append(file,button,name);file.dataset.workspacePicker="1";button.setAttribute("aria-hidden","true");name.setAttribute("aria-live","polite");
   const update=()=>{button.textContent=zh()?"选择文件":"Choose file";name.textContent=file.files?.[0]?.name||(zh()?"未选择文件":"No file selected");name.title=file.files?.[0]?.name||"";if(!file.getAttribute("aria-label")&&!file.closest("label"))file.setAttribute("aria-label",zh()?"选择本地文件":"Choose local file")};
   file.addEventListener("change",update);new MutationObserver(update).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});update();
 }
});
