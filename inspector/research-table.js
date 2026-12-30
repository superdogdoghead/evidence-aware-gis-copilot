/* Shared literal CSV-header reader for research workflows. Server validates every row. */
"use strict";
(()=>{
function parseHeader(text){let row=[],cell="",quoted=false,started=false,src=text.replace(/^\uFEFF/,"");for(let i=0;i<src.length;i++){let c=src[i];if(quoted){if(c==='"'&&src[i+1]==='"'){cell+='"';i++}else if(c==='"')quoted=false;else cell+=c;continue}if(c==='"'&&!started){quoted=true;started=true;continue}if(c===','){row.push(cell);cell="";started=false;continue}if(c==='\n'||c==='\r'){row.push(cell);break}cell+=c;started=true;if(i===src.length-1)row.push(cell)}
 if(quoted||!row.length||row.length>100||row.some(x=>!x||x.trim()!==x||/[\r\n]/.test(x))||new Set(row).size!==row.length)throw Error("CSV header invalid");
 return row;
}
let active=false,editing=false;
function localizeFocus(){const layout=document.querySelector(".sc-layout"),btn=document.getElementById("editSetup");if(!layout||!btn)return;
 const zh=document.documentElement.lang==="zh-CN";layout.classList.toggle("research-result-focused",active&&!editing);btn.hidden=!active;btn.textContent=editing?(zh?"收起输入设置":"Hide input settings"):(zh?"编辑输入设置":"Edit input settings");btn.setAttribute("aria-expanded",String(editing));const label=document.querySelector(".research-detail-label");if(label)label.textContent=zh?"详细指标及说明":"Detailed metrics and definitions";
 btn.onclick=()=>{editing=!editing;localizeFocus();if(editing)layout.querySelector(".setup").scrollIntoView({block:"start"});else document.getElementById("results").scrollIntoView({block:"start"})};
}
function setResultFocus(value){if(value!==active){active=value;editing=false;if(value){for(const id of ["metricDetails","rowDetails"]){const d=document.getElementById(id);if(d)d.open=false}}}localizeFocus()}
window.ResearchTable={parseHeader,setResultFocus};
})();
