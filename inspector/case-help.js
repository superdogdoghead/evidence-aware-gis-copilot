"use strict";
const s=document.querySelector("#lang");
try{s.value=localStorage.getItem("gis-copilot-language")==="zh-CN"?"zh-CN":"en";}catch(_){}
function show(){document.documentElement.lang=s.value;for(const e of document.querySelectorAll("[data-lang]"))e.hidden=e.dataset.lang!==s.value;}
s.onchange=()=>{try{localStorage.setItem("gis-copilot-language",s.value);}catch(_){}show();};show();
