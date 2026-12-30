/* Shared literal CSV-header reader for research workflows. Server validates every row. */
"use strict";
(()=>{
function parseHeader(text){let row=[],cell="",quoted=false,started=false,src=text.replace(/^\uFEFF/,"");for(let i=0;i<src.length;i++){let c=src[i];if(quoted){if(c==='"'&&src[i+1]==='"'){cell+='"';i++}else if(c==='"')quoted=false;else cell+=c;continue}if(c==='"'&&!started){quoted=true;started=true;continue}if(c===','){row.push(cell);cell="";started=false;continue}if(c==='\n'||c==='\r'){row.push(cell);break}cell+=c;started=true;if(i===src.length-1)row.push(cell)}
 if(quoted||!row.length||row.length>100||row.some(x=>!x||x.trim()!==x||/[\r\n]/.test(x))||new Set(row).size!==row.length)throw Error("CSV header invalid");
 return row;
}
window.ResearchTable={parseHeader};
})();
