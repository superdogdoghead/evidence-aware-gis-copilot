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

/* Presentation-only research diagnostics over already sealed per-ID evidence. */
(()=> {
 const NS="http://www.w3.org/2000/svg";
 const el=(tag,text,cls)=>{let n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
 const svg=(tag,a={})=>{let n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(a))n.setAttribute(k,String(v));return n};
 const title=(n,text)=>{let t=svg("title");t.textContent=text;n.append(t)};
 const T=(lang,en,zh)=>lang==="zh-CN"?zh:en;
 const num=(v,lang)=>v==null?"—":new Intl.NumberFormat(lang==="zh-CN"?"zh-CN":"en",{maximumSignificantDigits:6}).format(v);
 const finite=v=>typeof v==="number"&&Number.isFinite(v);
 function quantile(sorted,p){if(!sorted.length)return null;const pos=(sorted.length-1)*p,lo=Math.floor(pos),hi=Math.ceil(pos);return sorted[lo]+(sorted[hi]-sorted[lo])*(pos-lo)}
 function distribution(values){
   const sorted=[...values].filter(finite).sort((a,b)=>a-b);
   return {n:sorted.length,min:sorted[0]??null,q1:quantile(sorted,.25),median:quantile(sorted,.5),q3:quantile(sorted,.75),max:sorted.at(-1)??null,
      negative:sorted.filter(v=>v<0).length,tie:sorted.filter(v=>v===0).length,positive:sorted.filter(v=>v>0).length};
 }
 function paired(result,metric,subset="all"){
   const base=result.config.columns.indexOf(result.config.baseline);
   const scoped=result.rows.filter(r=>metric==="signedDelta"?r.baseline_deltas.every(finite):r.status==="scored"&&r.errors.every(e=>e&&finite(e.absolute_error)));
   const rows=scoped.filter(r=>metric==="pairedRelative"?r.observation>0:metric==="signedDelta"?true:subset==="zero"?r.observation===0:subset==="positive"?r.observation>0:true);
   const series=result.models.map((m,i)=>{
     if(i===base)return null;
     const values=rows.map(r=>({id:r.stable_id,value:metric==="signedDelta"?r.baseline_deltas[i]:metric==="pairedRelative"?100*(r.errors[i].relative_absolute_error-r.errors[base].relative_absolute_error):r.errors[i].absolute_error-r.errors[base].absolute_error}));
     const d=distribution(values.map(v=>v.value));let extreme=null;for(const v of values)if(!extreme||Math.abs(v.value)>Math.abs(extreme.value))extreme=v;
     return {index:i,stats:d,extreme,values};
   }).filter(Boolean);
   return {base,metric,subset,n:rows.length,eligible:scoped.length,zero:scoped.filter(r=>r.observation===0).length,positive:scoped.filter(r=>r.observation>0).length,series};
 }
 function widths(result){
   const rows=result.rows.filter(r=>r.methods.every(m=>m.status==="valid"&&finite(m.width)));
   return {n:rows.length,series:result.methods.map((m,i)=>({index:i,stats:distribution(rows.map(r=>r.methods[i].width))}))};
 }
 function boxChart(stats,domain,lang,unit,centered){
   const root=svg("svg",{viewBox:"0 0 360 44",role:"img","aria-label":T(lang,"Min, first quartile, median, third quartile, max","最小值、第一四分位数、中位数、第三四分位数、最大值")+": "+[stats.min,stats.q1,stats.median,stats.q3,stats.max].map(v=>num(v,lang)).join(" / ")+" "+unit});
   if(!stats.n)return root;
   const [lo,hi]=domain,px=v=>hi===lo?180:14+(v-lo)/(hi-lo)*332;
   root.append(svg("rect",{x:14,y:4,width:332,height:28,rx:4,fill:"#f1f5f6"}));
   if(centered){root.append(svg("rect",{x:14,y:4,width:166,height:28,fill:"#eaf2f8"}),svg("rect",{x:180,y:4,width:166,height:28,fill:"#fbf1e7"}),svg("line",{x1:180,y1:2,x2:180,y2:34,stroke:"#6f8791","stroke-dasharray":"3 2"}))}
   const a=px(stats.min),b=px(stats.max),q1=px(stats.q1),q3=px(stats.q3),median=px(stats.median);
   root.append(svg("line",{x1:a,y1:18,x2:b,y2:18,stroke:"#516a79","stroke-width":1.5}),svg("line",{x1:a,y1:12,x2:a,y2:24,stroke:"#516a79","stroke-width":1.5}),svg("line",{x1:b,y1:12,x2:b,y2:24,stroke:"#516a79","stroke-width":1.5}));
   const box=svg("rect",{x:Math.min(q1,q3),y:8,width:Math.max(1,Math.abs(q3-q1)),height:20,rx:2,fill:"#b8dcd9",stroke:"#167f78","stroke-width":1.5});title(box,T(lang,"Middle 50% / IQR","中间50% / 四分位距")+": "+num(stats.q1,lang)+" – "+num(stats.q3,lang)+" "+unit);root.append(box,svg("line",{x1:median,y1:6,x2:median,y2:30,stroke:"#113c4f","stroke-width":3}));
   for(const [x,v,anchor] of [[14,lo,"start"],[346,hi,"end"]]){const n=svg("text",{x,y:42,"font-size":9,"text-anchor":anchor,fill:"#4c6575"});n.textContent=num(v,lang);root.append(n)}
   if(centered&&hi!==lo){const n=svg("text",{x:180,y:42,"font-size":9,"text-anchor":"middle",fill:"#4c6575"});n.textContent="0";root.append(n)}
   return root;
 }
 function smartTable(heads,rows){
   const tab=el("table"),th=el("thead"),tr=el("tr");for(const v of heads){let h=el("th",v);h.scope="col";tr.append(h)}th.append(tr);const b=el("tbody");for(const row of rows){let r=el("tr");for(const v of row)r.append(el("td",v));b.append(r)}tab.append(th,b);const wrap=el("div",null,"rv-table");wrap.append(tab);return wrap;
 }
 function inspectScenario(host,r,id,labels,lang,metric){
   const row=r.rows.find(x=>x.stable_id===id);
   if(!row){host.replaceChildren();return}
   const base=r.config.columns.indexOf(r.config.baseline),unit=r.config.unit;
   host.replaceChildren(el("h4",T(lang,"Selected stable ID","选中稳定 ID")+": "+id));
   host.append(el("p",T(lang,"Reference","参考值")+": "+num(row.observation,lang)+" "+unit+(row.status!=="scored"?" · "+T(lang,"Not scored","未评分"):""),"rv-small"));
   const heads=[T(lang,"Method","方法"),T(lang,"Estimate","估计"),T(lang,"Absolute error","绝对误差"),T(lang,"Paired change","配对变化")];
   const rows=labels.map((v,i)=>[v,num(row.values[i],lang),num(row.errors[i]?.absolute_error,lang),num(metric==="signedDelta"?row.baseline_deltas[i]:metric==="pairedRelative"&&row.observation>0&&row.errors[i]&&row.errors[base]?100*(row.errors[i].relative_absolute_error-row.errors[base].relative_absolute_error):metric==="pairedAbs"&&row.errors[i]&&row.errors[base]?row.errors[i].absolute_error-row.errors[base].absolute_error:null,lang)]);
   host.append(smartTable(heads,rows));
 }
 function renderPaired(host,result,labels,lang,metric,subset="all",onInspect=null){
   const r=paired(result,metric,subset),unit=metric==="pairedRelative"?T(lang,"percentage points","百分点"):result.config.unit;
   host.replaceChildren();host.dataset.sampleN=r.n;
   const label=metric==="signedDelta"?T(lang,"Scenario minus baseline; not accuracy","情景减基准；并非准确度"):metric==="pairedRelative"?T(lang,"Absolute relative error minus baseline (positive reference only)","绝对相对误差减基准（仅正参考值）"):T(lang,"Absolute error minus baseline","绝对误差减基准");
   const summary=el("p",label+" · "+T(lang,"Common n","共同样本数")+" = "+r.n+" · "+unit+" · "+T(lang,"Baseline","基准")+" "+labels[r.base],"rv-small");host.append(summary);if(metric==="pairedAbs")host.append(el("small",T(lang,"Scored reference: zero","已评分参考：零值")+" "+r.zero+" / "+T(lang,"positive","正值")+" "+r.positive,"rv-small"));
   if(!r.n){host.append(el("p",T(lang,"No eligible common sample for this view; missing or excluded is not zero.","该视图没有共同有效样本；缺失或排除不等于零。"),"rv-empty"));return r}
   const max=Math.max(0,...r.series.flatMap(s=>[Math.abs(s.stats.min??0),Math.abs(s.stats.max??0)])),domain=[-max,max];
   const detail=el("div",null,"rv-detail");detail.hidden=true;
   for(const s of r.series){
      const d=s.stats,row=el("div",null,"rv-dist-row");row.dataset.methodIndex=s.index;row.dataset.stats=JSON.stringify(d);
      const info=el("div",null,"rv-dist-label");info.append(el("strong",labels[s.index]),el("small",T(lang,"Median","中位数")+" "+num(d.median,lang)+" · IQR "+num(d.q1,lang)+"–"+num(d.q3,lang)));row.append(info,boxChart(d,domain,lang,unit,true));
      const data=el("div",null,"rv-dist-counts");data.append(el("span",d.negative+" "+(metric==="signedDelta"?T(lang,"lower","降低"):T(lang,"improved","改善")),"rv-neg"),el("span",d.tie+" "+T(lang,"unchanged","不变")),el("span",d.positive+" "+(metric==="signedDelta"?T(lang,"higher","升高"):T(lang,"worsened","变差")),"rv-pos"));
      if(s.extreme){const inspect=el("button",T(lang,"Inspect max |Δ|","查看最大 |Δ|"));inspect.type="button";inspect.dataset.inspectId=s.extreme.id;inspect.title=s.extreme.id+" · "+num(s.extreme.value,lang)+" "+unit;inspect.onclick=()=>{if(onInspect)onInspect(s.extreme.id);else{detail.hidden=false;inspectScenario(detail,result,s.extreme.id,labels,lang,metric)}};data.append(inspect)}
      row.append(data);host.append(row);
   }
   host.append(el("small",T(lang,"Whiskers: min–max; box: Q1–Q3; line: median; Not a probability interval.","线须：最小–最大；箱体：Q1–Q3；竖线：中位数；并非概率区间。")+(metric==="signedDelta"?"":T(lang," Improved / worsened = smaller / larger absolute error against this reference, not independent accuracy."," 改善／变差指相对此参考值的绝对误差变小／变大，不代表独立准确率。")),"rv-small"));
   if(!onInspect)host.append(detail);
   return r;
 }
 function renderWidths(host,r,lang){
   const w=widths(r),unit=r.config.unit;host.replaceChildren();host.dataset.sampleN=w.n;host.append(el("p",T(lang,"Common valid intervals","共同有效区间")+" n="+w.n+" · "+unit,"rv-small"));
   if(!w.n){host.append(el("p",T(lang,"No common valid interval sample.","没有共同有效区间样本。"),"rv-empty"));return w}
   const max=Math.max(0,...w.series.map(s=>s.stats.max??0));
   for(const s of w.series){let row=el("div",null,"rv-dist-row"),info=el("div",null,"rv-dist-label");row.dataset.methodIndex=s.index;row.dataset.stats=JSON.stringify(s.stats);info.append(el("strong",r.methods[s.index].label),el("small",T(lang,"Median","中位数")+" "+num(s.stats.median,lang)+" · IQR "+num(s.stats.q1,lang)+"–"+num(s.stats.q3,lang)));row.append(info,boxChart(s.stats,[0,max],lang,unit,false));host.append(row)}
   host.append(el("small",T(lang,"Distribution of widths across common valid IDs (min–max, Q1–Q3, median); not uncertainty of the width itself.","共同有效 ID 的宽度分布（最小–最大、Q1–Q3、中位）；并非宽度自身的不确定性。"),"rv-small"));return w;
 }
 function renderPredictive(host,r,lang){
   host.replaceChildren();const n=r.sample.reference_scored_n;
   if(!r.config.reference||!["central_prediction","other_prediction"].includes(r.config.kind)||!n){host.append(el("p",T(lang,"No common scored predictive sample; coverage and score unavailable.","没有共同评分的预测区间样本；无法计算覆盖率和评分。"),"rv-empty"));return}
   host.dataset.sampleN=n;
   host.append(el("p",T(lang,"Same scored IDs","同一评分样本")+" n="+n+" · "+T(lang,"Declared nominal","声明名义水平")+" "+num(r.config.nominal,lang)+"% · "+r.config.unit,"rv-small"));
   for(const m of r.methods){
      const v=m.reference_metrics,row=el("div",null,"rv-pred-row");row.dataset.covered=v.covered_n;row.dataset.below=v.below_n;row.dataset.above=v.above_n;row.dataset.width=v.mean_width_scored;row.dataset.coverage=v.empirical_coverage_pct;if(r.score_source)row.dataset.score=v.mean_interval_score;
      let info=el("div",null,"rv-dist-label");info.append(el("strong",m.label),el("small",T(lang,"Below / inside / above","低于 / 区间内 / 高于")+" "+v.below_n+" / "+v.covered_n+" / "+v.above_n));
      let graphic=svg("svg",{viewBox:"0 0 360 42",role:"img","aria-label":T(lang,"Empirical coverage","实测覆盖率")+" "+num(v.empirical_coverage_pct,lang)+"%, "+T(lang,"nominal","名义")+" "+num(r.config.nominal,lang)+"%"});const x=p=>14+p/100*332;
      graphic.append(svg("rect",{x:14,y:6,width:332,height:23,rx:4,fill:"#e6ecef"}),svg("rect",{x:14,y:6,width:x(v.empirical_coverage_pct)-14,height:23,rx:4,fill:"#257c79"}),svg("line",{x1:x(r.config.nominal),x2:x(r.config.nominal),y1:2,y2:33,stroke:"#ac5c17","stroke-width":3,"stroke-dasharray":"3 2"}));
      for(const [pos,label,anchor] of [[14,"0%","start"],[346,"100%","end"]]){let t=svg("text",{x:pos,y:41,"font-size":9,"text-anchor":anchor,fill:"#51697a"});t.textContent=label;graphic.append(t)}
      const vals=el("div",null,"rv-pred-values");vals.append(el("strong",num(v.empirical_coverage_pct,lang)+"%"),el("span",T(lang,"Scored width","评分宽度")+" "+num(v.mean_width_scored,lang)),...(r.score_source?[el("span",T(lang,"Score","区间评分")+" "+num(v.mean_interval_score,lang))]:[]));row.append(info,graphic,vals);host.append(row);
   }
   host.append(el("small",T(lang,"Dashed marker = declared nominal coverage. Width and score (if applicable) use this same scored sample. Narrower is not automatically better; no independence or calibration outside the sample is established.","虚线＝声明的名义覆盖率；宽度与评分（适用时）使用同一评分样本。更窄不自动代表更好；未证实独立性或样本外校准。"),"rv-small"));
 }
 function renderIntervalSample(host,r,id,lang){
   const row=r.rows.find(v=>v.stable_id===id);host.replaceChildren();if(!row)return;
   host.append(el("p",T(lang,"Stable ID","稳定 ID")+" "+id+" · "+r.config.unit+" · "+(row.status==="scored"?T(lang,"Scored common outcome","已评分共同结果"):T(lang,"Descriptive / unscored","描述性 / 未评分")),"rv-small"));
   const showObs=row.status==="scored"&&finite(row.observation),values=row.methods.flatMap(m=>m.status==="valid"?[m.lower,m.upper,...(finite(m.point)?[m.point]:[])]:[]);if(showObs)values.push(row.observation);
   const lo=Math.min(...values),hi=Math.max(...values),x=v=>lo===hi?180:14+(v-lo)/(hi-lo)*332;
   row.methods.forEach((m,i)=>{
    const line=el("div",null,"rv-dist-row"),info=el("div",null,"rv-dist-label");info.append(el("strong",r.methods[i].label),el("small",num(m.lower,lang)+" – "+num(m.upper,lang)));line.append(info);
    if(m.status!=="valid"){line.append(el("span",T(lang,"Invalid or missing bounds; not plotted","边界无效或缺失；不绘制"),"rv-small"));host.append(line);return}
    const g=svg("svg",{viewBox:"0 0 360 40",role:"img","aria-label":r.methods[i].label+" "+num(m.lower,lang)+" – "+num(m.upper,lang)+", "+T(lang,"point","点估计")+" "+num(m.point,lang)+(showObs?", "+T(lang,"observed","观测")+" "+num(row.observation,lang):"")});
    g.append(svg("rect",{x:14,y:5,width:332,height:25,rx:4,fill:"#edf3f5"}),svg("line",{x1:x(m.lower),x2:x(m.upper),y1:17,y2:17,stroke:"#257c79","stroke-width":5}),svg("line",{x1:x(m.lower),x2:x(m.lower),y1:8,y2:26,stroke:"#257c79","stroke-width":2}),svg("line",{x1:x(m.upper),x2:x(m.upper),y1:8,y2:26,stroke:"#257c79","stroke-width":2}));
    if(finite(m.point))g.append(svg("circle",{cx:x(m.point),cy:17,r:4,fill:"#fff",stroke:"#173b48","stroke-width":2}));
    if(showObs)g.append(svg("line",{x1:x(row.observation),x2:x(row.observation),y1:2,y2:31,stroke:"#c04e2d","stroke-width":2,"stroke-dasharray":"3 2"}));
    for(const [pos,v,anchor] of [[14,lo,"start"],[346,hi,"end"]]){const t=svg("text",{x:pos,y:39,"font-size":9,"text-anchor":anchor,fill:"#51697a"});t.textContent=num(v,lang);g.append(t)}
    line.append(g,el("small",T(lang,"Width","宽度")+" "+num(m.width,lang)+(showObs?" · "+T(lang,({covered:"Inside",below:"Below",above:"Above"})[m.outcome]||"Unscored",({covered:"区间内",below:"低于",above:"高于"})[m.outcome]||"未评分"):""),"rv-small"));host.append(line)
   });
   host.append(el("small",T(lang,"Circle = declared point estimate; shared scale; dashed line = scored observed value (predictive only). Missing or reversed bounds are not repaired.","圆点＝声明的点估计；共用尺度；虚线＝已评分观测值（仅预测区间）。缺失或反向边界不修复。"),"rv-small"));
 }
 window.ResearchVisuals={distribution,paired,widths,renderPaired,renderWidths,renderPredictive,renderIntervalSample,inspectScenario};
})();
