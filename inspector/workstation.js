"use strict";
// Shared, small task navigation that preserves each page's existing locale controls.
document.addEventListener("DOMContentLoaded",()=>{
 const a=document.createElement("a");
 a.href="/grid-support"; a.className="grid-nav"; a.dataset.gridNav="";
 const header=document.querySelector("header"); if(!header || ["/grid-support","/ancillary-area"].includes(location.pathname))return;
 const control=header.querySelector("label");
 header.insertBefore(a,control||null);
 const w=document.createElement("a");w.href="/ancillary-area";w.className="grid-nav";header.insertBefore(w,control||null);
 function localize(){a.textContent=document.documentElement.lang==="zh-CN"?"统计格网重建":"Rebuild grid cells";w.textContent=document.documentElement.lang==="zh-CN"?"辅助权重插值":"Weighted interpolation";}
 localize();new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
});
