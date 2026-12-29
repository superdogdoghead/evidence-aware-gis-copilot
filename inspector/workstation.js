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
