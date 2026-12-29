"use strict";
const zh=Object.fromEntries(`local|本地计算
language|语言
eyebrow|空间分析 · 证据复核
title|你想用空间数据解决什么问题？
lead|从实际任务出发，检查数据、比较空间或统计方法，并带着明确的假设和证据交付结果。
scopes|个分析工作区
scopeNote|三条引导流程 · 本地文件
guided|引导式任务
guidedNote|常见的完整工作流程，从这里开始。
twoFiles|双文件预检
pointGuide|寻找观测点的空间候选
pointGuideDesc|同时选择一个点图层和一个面图层，确认点的含义，复核内部、边界、多归属和邻近候选。
startPoint|开始点面复核 →
connected|连贯工作流
gridGuide|统计格网参考点 → 区域总量
gridGuideDesc|按已知规范重建格网面，直接复用已核验的支撑，再用面积、面权重或原生栅格权重分配；双法使用同一观测目标评估。
startGrid|开始格网分配 →
crossGuide|粗细格网核对与方法验证
crossGuideDesc|本地裁剪原始统计 CSV/ZIP、明确对齐格网，对发布格进行面积及栅格权重法对照；官方粗总量只对账。
startCross|开始跨尺度受控实验 →
tools|全部分析工作区
toolsNote|七个已经实现的模块，按数据和研究问题选择。
all|全部
quality|数据质量
transfer|属性关联
aggregate|空间估计
vector|矢量
raster|栅格 + 矢量
polyTitle|面面对应与属性质量复核
polyUse|比较建筑轮廓、土地地块或地图库存。
polyMethod1|重叠、IoU、一对多、研究区（AOI）；阈值方案敏感性对照。
polyMethod2|字段概况、单位声明、兼容性与属性比较。
polyMethod3|地图钻取、复核备注、项目保存及证据重绑定。
input|输入
output|输出
polyIn|两个面图层（GeoJSON / GeoPackage）
polyOut|GeoPackage · CSV · JSON · Markdown
openPoly|进入面面复核 →
pointTitle|点面空间候选复核
pointUse|检查传感器位置、地图出入口或观测点与区域的关系。
pointMethod1|区分内部、边界、多归属、无效与无候选。
pointMethod2|明确米制搜索半径，仅提供邻近候选，不自动关联。
pointMethod3|点级、面级复核、离线参考图与备注。
pointIn|点、面 GeoJSON
pointOut|GeoPackage · 候选 CSV · JSON · 项目
openGuide|进入引导模式 →
expert|专家模式
attrTitle|人工复核属性迁移
attrUse|将观测属性关联至区域，不在冲突值中悄悄选一个。
attrMethod1|声明对象、字段类型、共同含义、单位与日期。
attrMethod2|复核兼容建议、冲突及邻近备选值。
attrMethod3|明确接受或拒绝；未解决的派生值为空。
attrOut|GeoJSON · CSV · 证据 JSON
openAttr|进入属性迁移 →
gridTitle|统计格网重建
gridUse|从已发布的参考点恢复已知人口或统计网格的边界。
gridMethod1|确认投影米制 CRS、方格尺寸、原点与点坐标约定。
gridMethod2|阻止偏离格网或重复记录；保留原始编号和属性。
gridMethod3|格网地图、证据绑定、粗细核对和直接同源栅格受控实验。
gridIn|点 GeoJSON / CSV + 已有格网定义
gridOut|支撑面 GeoJSON · 证据 JSON
openGrid|进入格网重建 →
areaTitle|面积加权总量分配
areaUse|将人口、建筑数量或能源等可加总量从源区分配至不同边界。
areaMethod1|假设源区内均匀分布；仅限非负可加总量。
areaMethod2|面积比例、贡献量、覆盖及未分配余量；无支撑不等于总量为零。
areaMethod3|检查守恒，与留出观测 CSV 验证当前估计。
areaIn|源区总量与目标面 GeoJSON 图层
areaOut|GeoPackage · CSV · JSON · 项目
openArea|进入面积分配 →
weightedTitle|辅助权重插值
weightedUse|检查有依据的建筑掩膜或密度权重是否改变分配估计。
weightedMethod1|支持面掩膜、密度权重；也支持原生 GeoTIFF 密度或像元总量权重，要求有效完整覆盖。
weightedMethod2|逐目标对照均匀法、加权法及剩余总量。
weightedMethod3|检查支撑与守恒，用同一批留出观测验证双法，或只比较数值差异。
weightedIn|源面 / 目标面 GeoJSON + 辅助 GeoJSON 或同 CRS GeoTIFF
vectorOut|GeoJSON · CSV · 证据 JSON
openWeighted|进入加权对照 →
rasterTitle|栅格分区统计
rasterUse|在区域内统计遥感数值、地类占比或可加像元总量。
rasterMethod1|预检波段、数据含义、CRS 和 NoData。
rasterMethod2|对照面积法与像元中心法的均值、类别占比或总量。
rasterMethod3|有效、缺失、栅格外覆盖及像元证据；各区独立计算。
rasterIn|本地北向上投影米制 GeoTIFF + 面 GeoJSON
openRaster|进入栅格分区 →
boundTitle|结果能够说明什么
boundDesc|空间候选不等于已验证身份；插值和方法差异不等于测量精度。格网仅从已发布的定义重建。观测验证仅衡量声明的对照样本误差；不能认证独立来源或外部泛化。栅格重叠或共享边界面区不能直接加总。
reproTitle|可复核，而非全自动
reproDesc|保留原文件，检查 CRS、单位、含义与覆盖，只交付当前结果对应的证据。各模块有输入上限；新开相同工作区前先保存。
legacyNote|专用旧版建筑研究（英文）
legacy|打开旧版工作区 →`.split("\n").map(row=>row.split("|")));
const selects=document.querySelectorAll("[data-t]"), original=new Map([...selects].map(el=>[el,el.textContent]));
const langSelect=document.getElementById("lang");
let lang="en";try{lang=(localStorage.getItem("gis-copilot-language")||localStorage.getItem("gis-point-language")||localStorage.getItem("gis-area-language"))==="zh-CN"?"zh-CN":"en";}catch(_){}
function localize(){
 document.documentElement.lang=lang;
 document.title=lang==="zh-CN"?"GIS Copilot · 全部功能":"GIS Copilot · Analysis tools";
 for(const el of selects)el.textContent=lang==="zh-CN"?zh[el.dataset.t]:original.get(el);
 langSelect.value=lang;langSelect.setAttribute("aria-label",lang==="zh-CN"?"语言":"Language");
 document.querySelector(".filterbar").setAttribute("aria-label",lang==="zh-CN"?"筛选分析工作区":"Filter workspaces");
}
langSelect.addEventListener("change",()=>{lang=langSelect.value==="zh-CN"?"zh-CN":"en";try{localStorage.setItem("gis-copilot-language",lang);}catch(_){}localize();});
const cards=[...document.querySelectorAll(".tool-card")],filters=[...document.querySelectorAll(".filter")];
filters.forEach(button=>button.addEventListener("click",()=>{const f=button.dataset.filter;filters.forEach(b=>b.setAttribute("aria-pressed",String(b===button)));cards.forEach(card=>card.hidden=f!=="all"&&!card.dataset.group.split(" ").includes(f));document.getElementById("visibleCount").textContent=cards.filter(c=>!c.hidden).length+" / "+cards.length;}));
localize();
