"use strict";
// Presentation-only bindings. Never localize control values, field names, notes,
// project payloads or raw JSON. Switching updates existing text nodes in place.
const I18N = (() => {
  const pairs = `
Color review relations|按复核关系着色
Fit filtered|适配筛选范围
Complex correspondence|复杂对应关系
1:1 with review cue|1:1 有复核提示
1:1 without review cue|1:1 无复核提示
Map relation categories|地图关系分类
Queue order|队列排序
Source order|源顺序
Review cues first|优先复核线索
← Previous unresolved|← 上一待处理
Next unresolved →|下一待处理 →
Threshold comparison results|阈值比较结果
Compare with previous version|与上一版本比较
Use the exact previous project and GeoJSON files. Same coverage, rules and stable record IDs required. No decisions transfer.|使用完全一致的旧项目及 GeoJSON。范围、规则和稳定记录 ID 必须相同。不迁移复核决定。
Previous project JSON|旧项目 JSON
Previous primary GeoJSON|旧主图层 GeoJSON
Previous comparison GeoJSON|旧对比图层 GeoJSON
Primary stable ID property|主图层稳定 ID 字段
Comparison stable ID property|对比图层稳定 ID 字段
I confirm the same coverage, source roles and persistent record IDs.|我确认范围、源角色及持久记录 ID 相同。
Verify saved version report (optional)|核验已保存的版本报告（可选）
Compare versions →|比较版本 →
Download version evidence JSON|下载版本证据 JSON
Clear version view|清除版本视图
Previous-only records|仅旧版本的记录
Version changes to review|待复核版本变化
New records|新增记录
Changed evidence|证据变化
Unchanged evidence|证据不变
Not comparable|不可比
Download QGIS + evidence ZIP|下载 QGIS 与证据 ZIP
Extract and open review.qgs in QGIS. GIS layers: selected scope; evidence and notes: all cases. Includes original geometries, no original source files.|解压后用 QGIS 打开 review.qgs。GIS 图层：所选范围；证据及备注：全部案例。包含原始几何，不含原始源文件。
Threshold sensitivity|阈值敏感性
Replace the remaining synthetic layer before comparing your own data|比较真实数据前，请替换剩余的合成图层
Same sources and scope. Minimum intersection area is fixed. Candidate if area passes AND (IoU passes OR both coverage limits pass).|固定数据、范围和最小相交面积。候选须通过面积门槛，且通过 IoU 或同时满足两个覆盖率门槛。
+ Scheme|+ 方案
Compare schemes →|对照方案 →
Reopen sensitivity JSON|重开敏感性证据 JSON
Choose sensitivity evidence file|选择敏感性证据文件
Explore all GIS Copilot tools|浏览 GIS Copilot 全部功能
Choose an analysis by data, purpose and output.|按输入数据、目的和输出选择分析。
Other guided task|其他引导任务
Grid reference points → zone totals|格网参考点 → 区域总量
Rebuild documented supports, then allocate directly with a verified evidence chain.|重建有文档依据的支撑面，再直接分配并核验证据链。
Review point attributes|点属性迁入审核
Find spatial candidates (guided)|寻找空间候选（引导）
Point-to-polygon review|点与面对应审核
Area total allocation|区域总量分配
Locating map centre locally...|正在本地计算地图中心……
Open location in OpenStreetMap ↗|在 OpenStreetMap 中查看位置 ↗
External site · location and IP shared|外部网站 · 将提供位置及 IP
Offline reference map|离线参考底图
Load local WGS84 GeoJSON roads and named places (lines / points). Context only; no online tiles, no effect on analysis or saved evidence.|载入本地 WGS84 GeoJSON 道路和地名（线／点）。仅用于定位，不请求在线瓦片，不影响分析或保存的证据。
Local reference GeoJSON|本地参考 GeoJSON
Show reference|显示参考图层
Remove reference|移除参考图层
No reference loaded|尚未载入参考图层
Opening the OSM link leaves this local app and shares map location and your IP with OpenStreetMap. No requests are made unless you open it.|打开 OSM 链接将离开本地应用，并向 OpenStreetMap 提供地图位置与您的 IP。只有主动打开才会访问。
Local context ·|本地参考 ·
Choose local reference file|选择本地参考文件
Map location unavailable for this view|当前视图无法获得地图位置
Open both layers first|请先打开两个图层
Reference must be a WGS84 GeoJSON FeatureCollection|参考图层必须是 WGS84 GeoJSON FeatureCollection
Reference must be WGS84 GeoJSON (longitude / latitude)|参考图层必须为 WGS84 GeoJSON（经度／纬度）
Reference supports only LineString / MultiLineString / Point|参考图层仅支持线、多线或点
Generic Spatial Research · Spatial Data Inspector|通用空间研究 · 空间数据检查器
Spatial Data Inspector|空间数据检查器
Building Research|建筑研究（英文）
Generic Spatial Research|通用空间研究
Open project|打开项目
1   Import|1   导入
2   Explore|2   探索
3   Compare|3   比较
4   Deliver|4   交付
All flagged cases|全部线索案例
Primary unpaired|主源无候选
Comparison unpaired|对比源无候选
Complex relation|复杂关系
Geometry warning|几何提示
Attribute attention|属性差异
Attribute check|属性待确认
Pending incl. investigation|待处理（含需调查）
Next pending →|下一待处理 →
Priority review queue|优先复核队列
Local deterministic analysis · AI not enabled|本地确定性分析 · 未启用 AI
Starting local workspace…|正在启动本地工作区…
Polygon layers|多边形图层
GeoJSON or GeoPackage · up to 64 MiB each|GeoJSON 或 GeoPackage · 每个文件最多 64 MiB
Check spatial correspondence →|检查空间对应关系 →
Explore fields (optional) →|探索字段（可选） →
Rebind saved project|重新绑定已保存项目
Research objective|研究目标
What are you comparing?|要比较什么？
Scope & thresholds|范围与阈值
Common study area (AOI)|共同研究区域（AOI）
Study area mode|研究区域模式
All sources (default)|所有数据源（默认）
Explicit AOI (GeoJSON or map box)|指定 AOI（GeoJSON 或地图框选）
AOI GeoJSON (Polygon / MultiPolygon)|AOI GeoJSON（多边形/多部件多边形）
AOI CRS override (optional)|AOI 坐标参考系覆盖（可选）
e.g. EPSG:3857 (blank = file CRS / RFC 7946)|如 EPSG:3857（留空 = 文件 CRS / RFC 7946）
Draw rectangle on map|在地图上绘制矩形
Clear AOI|清除 AOI
No AOI loaded · All sources active|未加载 AOI · 所有数据源有效
Field mappings (optional)|字段映射（可选）
Geometry correspondence runs without mappings. Add pairs only for optional attribute comparison.|无需映射即可执行几何对应分析；如需属性比较，再添加字段对。
+ Pair fields|+ 配对字段
Refresh profiles|刷新字段概况
Compare candidates →|比较候选项 →
Local delivery|本地交付
Full evidence includes raw observations and review notes. Check sensitive fields before sharing.|完整证据包含原始观测和复核备注；共享前请检查敏感字段。
Save project|保存项目
Markdown report|Markdown 报告
Evidence JSON|证据 JSON
Export review layers (GIS)|导出复核图层（GIS）
Exports only review fields and original valid geometries (no unrelated raw attributes). Check sensitive review notes before sharing. Full evidence remains in Project / Evidence JSON / Markdown above.|仅导出复核字段和原始有效几何（不含无关原始属性）。共享前检查敏感复核备注。完整证据保留在上方项目、证据 JSON 和 Markdown 中。
Export scope|导出范围
All cases|全部案例
Current filtered cases|当前筛选案例
GeoPackage (.gpkg)|GeoPackage（.gpkg）
Features CSV|要素 CSV
Candidate pairs CSV|候选对 CSV
Study area|研究区域
Primary · solid|主图层 · 实线
Comparison · dashed|对比图层 · 虚线
Focus map|聚焦地图
Spatial review overview|空间复核概览
Local footprints. Select candidates from the list below.|本地空间轮廓。可从下方列表选择候选项。
Compare two polygon layers|比较两个多边形图层
Open your files for geometry-first spatial review or explore a prepared study.|打开文件，先复核空间几何；或探索预设案例。
Explore forest example →|探索森林示例 →
Synthetic data · includes reviewed field settings|合成数据 · 包含预设复核字段
Highlight filtered review cases|高亮筛选的复核案例
Zoom to case|缩放至案例
Fit all|显示全域
Zoom out|缩小地图
Zoom in|放大地图
Filter by relation|按空间关系筛选
Anomalies (1:N, N:1, N:N, weak, no candidate)|待复核线索（1:N、N:1、N:N、弱重叠、无候选）
Candidate components (all)|候选连通分组（全部）
One-to-many (1:N)|一对多（1:N）
Many-to-one (N:1)|多对一（N:1）
Many-to-many (N:N)|多对多（N:N）
Weak overlap (IoU < 0.5)|弱重叠（IoU < 0.5）
Competing below threshold|阈值下竞争候选
Crosses AOI boundary|跨越 AOI 边界
No candidate|无候选
One-to-one (1:1)|一对一（1:1）
Filter by review status|按复核状态筛选
All review states|全部复核状态
Unreviewed|未复核
Reviewed|已记录复核
Needs investigation|待进一步调查
Review completed|复核完成
Excluded from further review|不再复核
Decision recorded|已记录决定
Find a case|查找案例
← Prev|← 上一页
Next →|下一页 →
Clear filters & locate in list|清除筛选并定位案例
Research evidence|研究证据
Select two layers, then explore their fields. No mapping is confirmed automatically.|选择两个图层，再探索其字段。不会自动确认任何映射。
Unsaved review notes|存在未保存的复核备注
Save project first|先保存项目
Continue without saving|不保存并继续
Cancel|取消
Current snapshot is historical/stale and cannot be exported. Cancel to keep reviewing or continue to archive prior reviews as read-only history.|当前快照已成为历史或失效，无法导出。取消可保留复核状态；继续将旧复核归档为只读历史。
Replacing a source layer will start a new snapshot; prior reviews will stay historical only.|替换源图层将创建新快照；先前的复核仅作为历史记录保留。
Running geometry-first correspondence with changed settings or sources will create a new snapshot.|设置或数据源变更后运行几何对应分析将创建新快照。
Exploring fields from scratch will clear the active comparison view.|重新探索字段将清除当前比较视图。
Refreshing profiles with modified settings will leave the active comparison view.|按修改后的设置刷新概况将退出当前比较视图。
Recomputing with modified settings will create a new snapshot; prior reviews will not transfer.|按修改后的设置重新计算将创建新快照；旧复核不会迁移至新快照。
Opening another project will replace the active workspace.|打开另一个项目将替换当前工作区。
Processing locally…|正在本地处理…
Choose two local polygon sources or open a saved project|选择两个本地多边形数据源，或打开已保存的项目
Draft edited · refresh profiles to apply changes|草稿已修改 · 刷新概况以应用变更
Source changed|数据源已更改
Configuration changed|配置已更改
New mapping|新增映射
New mapping draft added|已新增映射草稿
Mapping removed|映射已移除
AOI changed|AOI 已修改
AOI cleared|AOI 已清除
sources unavailable|数据源不可用
source mismatch|数据源不匹配
current|当前有效
Primary|主图层
Comparison|对比图层
primary|主图层
comparison|对比图层
Choose file|选择文件
Layer|图层
CRS override if required|必要时覆盖坐标参考系
Use source CRS|使用数据源 CRS
Open layer|打开图层
No supported polygon layer|没有受支持的多边形图层
Source identity|数据源标识
Ready to check spatial correspondence, explore fields, or rebind a project|可以检查空间对应、探索字段或重新绑定项目
Open the second layer|打开第二个图层
Check the layer and CRS, then open it|确认图层和 CRS 后打开
primary filter · blank = all|主图层筛选 · 留空 = 全部
comparison filter · blank = all|对比图层筛选 · 留空 = 全部
Equals|等于
min area m2|最小相交面积 m²
min area|最小相交面积
iou|IoU 阈值
larger fraction|较大重叠比例阈值
smaller fraction|较小重叠比例阈值
Field pair|字段对
Primary field|主图层字段
Comparison field|对比图层字段
Declared type|声明类型
Method|方法
continuous|连续值
integer|整数
categorical|分类值
text|文本
numeric|数值比较
exact|精确文本比较
observe|仅观察
Primary unit|主图层单位
Other unit|对比图层单位
± primary unit|± 主图层单位
± relative %|± 相对百分比
Parse numbers|解析数字
native|原生数值
decimal_string|十进制字符串
Missing values & provenance|缺失值与来源
primary sentinels · JSON array|主图层缺失标记 · JSON 数组
comparison sentinels · JSON array|对比图层缺失标记 · JSON 数组
Mapping source|映射依据
Mapping|映射状态
pending|待确认
confirmed|已确认
excluded|已排除
Conditional comparison|条件比较
Declare compatibility only with supporting knowledge. Unit conversion follows the local registry.|仅在具备支持证据时声明可比性。单位换算遵循本地单位表。
definition|定义
statistical object|统计对象
statistical_object|统计对象
aggregation|聚合方式
temporal basis|时间基准
temporal_basis|时间基准
conditions|适用条件
uncertainty|不确定性
Meaningful zero|零值具有实际意义
I declare compatibility|我声明满足可比条件
Remove|移除
Choose both fields or remove the empty mapping|请选择两个字段，或移除空映射
Confirm the mapping and complete the compatibility terms|请确认映射并补全可比条件
Field inventory|字段清单
Search fields|搜索字段
Scope distribution|范围内分布
Imported & geometry eligible|已导入及几何合格要素
Declared parsing by mapping|已声明的映射解析
Ignore in list|从列表忽略
Suggestions · unconfirmed|建议 · 未确认
Only manually paired fields enter comparison.|只有手动配对的字段进入比较。
No ambiguity flagged|未标记歧义
none|无
Spatial review map|空间复核地图
Rebind sources|重新绑定数据源
Historical evidence · rebind original files to restore map|历史证据 · 重新绑定原始文件以恢复地图
No eligible footprints|无合格空间轮廓
Spatial correspondence summary|空间对应关系摘要
Threshold candidate pairs|达到阈值的候选对
Candidate components|候选连通分组
No-candidate records|无候选记录
Total review cases|复核案例总数
Attribute comparison: Geometry-only mode (0 mappings · 0 evaluations · disagreement rate N/A, not 0%).|属性比较：仅几何模式（0 个映射 · 0 次评估 · 差异率不适用，而非 0%）。
Geometric overlap does not establish entity identity. Threshold correspondence proportions are not entity match accuracy. Features outside the AOI, no-candidate records, and coverage differences are not proof of missing data.|几何重叠不能证明实体身份。达到阈值的对应比例不等于实体匹配准确率。AOI 外要素、无候选记录与覆盖差异均不能证明数据缺失。
Spatial review cues|待复核线索
Restore matching draft|恢复对应草稿
No threshold candidate|无阈值候选
Review recorded|已记录复核
Historical results · recompute to resume review|历史结果 · 重新计算后恢复复核
Review cues are not confirmed errors. Filter → select a case → record a note → Deliver.|复核线索不是已确认错误。筛选 → 选择案例 → 记录备注 → 交付。
Show settings|显示设置
one to one|一对一
one to many|一对多
many to one|多对一
ambiguous many to many|多对多（歧义）
no candidate|无候选
weak overlap|弱重叠
competing below threshold|阈值下竞争候选
crosses aoi boundary|跨越 AOI 边界
weak|弱重叠
Attribute readiness|属性比较准备度
0 comparable · N/A|0 项可比 · 不适用
0 comparable · N/A — do not fabricate semantic declarations or treat literal equality as classification accuracy.|0 项可比 · 不适用。不要虚构语义声明，也不要将文本相等当作分类准确率。
Configured mappings|已配置映射
unpaired|未配对
Field|字段
Type / units|类型 / 单位
Non-null (Full / Scope / 1:1)|非空率（全量 / 范围 / 1:1）
Range / Top categories|范围 / 主要类别
No candidate field pairings suggested across these two layers.|两个图层间无字段配对建议。
+ Add as pending draft|+ 添加为待确认草稿
Advisory suggestion only · name or overlap similarity never establishes semantic or taxonomy equivalence.|仅供参考：名称或重叠相似不能证明语义或分类标准等价。
Advisory suggestion only · taxonomy and classification granularity are unverified; literal equality is not classification accuracy.|仅供参考：分类标准及粒度尚未验证；文本相等不等于分类准确率。
Advisory suggestion only · verify units, definition, spatial support, and temporal basis before declaring comparability.|仅供参考：声明可比性之前，应核实单位、定义、空间支撑与时间基准。
Cannot evaluate without existing fields on both sides.|双方均需存在字段方可评估。
Conditionally comparable under user declarations only; does not confirm real-world entity identity.|仅在用户声明条件下可比，不证明现实实体身份。
Not conditionally comparable yet; 0 comparable evaluations until evidence requirements are met.|暂不满足条件比较；证据要求满足前，可比评估数为零。
Select existing fields on both primary and comparison layers.|请选择主图层和对比图层中实际存在的字段。
Confirm explicit units for both sides from the controlled registry (m, cm, ft, m², ha, kWh, MWh, count, 1).|请确认双方在受控单位表中的明确单位（m、cm、ft、m²、ha、kWh、MWh、count、1）。
Numeric strings detected under native parsing; consider decimal_string parsing after verifying format.|原生解析检测到数值字符串；核实格式后考虑使用 decimal_string 解析。
Observed values in 1:1 candidates do not match the declared numeric type.|一对一候选中的观测值与声明数值类型不一致。
All 1:1 candidates have missing/null/sentinel values on at least one side within the current AOI/scope.|当前 AOI/范围内所有一对一候选至少一方存在缺失、空值或缺失标记。
Zero isolated 1:1 spatial candidates in the current AOI/scope.|当前 AOI/范围内没有独立一对一空间候选。
Declared semantically incompatible; excluded from conditional comparison.|已声明语义不兼容；不参与条件比较。
Taxonomy/classification equivalence is unverified; literal equality is not classification accuracy.|分类标准/体系等价性未验证；文本相等不等于分类准确率。
Explicit user compatibility declaration is required.|需要用户明确声明可比性。
Confirm the field pairing draft before formal comparison.|正式比较前请确认字段配对草稿。
Preflight generates advisory diagnostics only and never auto-confirms mappings.|预检仅生成建议性诊断，绝不自动确认映射。
Conditionally comparable reflects user-declared terms only, not verified entity identity.|条件可比仅反映用户声明，不是已验证的实体身份。
Literal text equality does not establish taxonomy or classification equivalence.|文本相等不能证明分类标准或体系等价。
No spatial candidate · does not prove missing data|无空间候选 · 不证明数据缺失
Spatial correspondence candidate · geometric overlap does not establish entity identity|空间对应候选 · 几何重叠不能证明实体身份
IoU|IoU
Overlap|相交面积
Primary area|主图层面积
Comparison area|对比图层面积
Compare original footprints; geometric overlap does not establish entity identity.|比较原始空间轮廓；几何重叠不能证明实体身份。
Overlap & members|重叠与成员
Historical review|历史复核
Review · save under Deliver|复核 · 请在交付页保存
Not reviewed|未复核
Workflow status|复核状态
Research notes|研究备注
Review does not establish scientific correctness.|记录复核不代表已证明科学正确性。
Historical reviews (previous snapshots · read-only)|历史复核（先前快照 · 只读）
No review cases|无复核案例
Geometry-only mode · 0 attribute evaluations. Open Explore to optionally pair fields.|仅几何模式 · 0 次属性评估。可在探索页配对字段。
Within relative tolerance|在相对容差以内
Outside relative tolerance|超出相对容差
Rounded · conditional on declared compatibility|显示值已舍入 · 以已声明的可比性为条件
Literal match|文本相同
Literal disagreement|文本不同
Raw observations|原始观测
Exact facts & citation|精确事实及引用
Open both layers first|请先打开两个图层
Profiles current · return to Compare for reviews|字段概况有效 · 返回比较进行复核
Recompute before export|导出前请重新计算
Profiles reflect the last computation. Refresh after changing scope or parsing.|概况反映上次计算；修改范围或解析后请刷新。
Run a comparison or explore layers before drawing on the map|在地图绘制前，请先执行比较或探索图层
Drag a rectangle on the map to define the common study area (AOI)|在地图上拖拽矩形，定义共同研究区域（AOI）
Map AOI rectangle validated (OGC:CRS84) · click Compare candidates to apply|地图 AOI 矩形已验证（OGC:CRS84）· 点击比较候选项以应用
AOI cleared · click Compare candidates to restore All sources|AOI 已清除 · 点击比较候选项以恢复所有数据源
Check spatial correspondence or explore fields first|请先检查空间对应关系或探索字段
Current comparison required · rebind or recompute|需要当前有效的比较结果 · 请重新绑定或计算
Population & exclusions (raw JSON)|样本总体与排除项（原始 JSON）
Forest example · synthetic data · select a plot to inspect its evidence|森林示例 · 合成数据 · 选择地块检查证据
Language|语言
Your two source layers|你的两份源图层
Choose and open each polygon file before starting the spatial check.|先选择并打开两份多边形文件，再开始空间检查。
Choose primary file|选择主图层文件
Choose comparison file|选择对比图层文件
Choose AOI file|选择 AOI 文件
Choose saved project file|选择已保存项目文件
Choose file…|选择文件…
No file selected|未选择文件
Comparison setup|比较设置
Spatial correspondence uses the current scope and thresholds. Change settings only when you need to.|空间对应采用当前范围与阈值。仅在需要时调整设置。
Next steps for evidence review|证据复核下一步
What to do next|下一步做什么
Review spatial cues|复核空间线索
Check attributes|检查属性可比性
Save / export evidence|保存 / 导出证据
Evidence-aware GIS Copilot · Spatial data QA|Evidence-aware GIS Copilot · 空间数据质量检查
Can these two spatial datasets support the same analysis?|这两份空间数据，能否支撑同一项分析？
Inspect geometric correspondence, decide which attributes are comparable, and deliver an evidence-backed review.|检查几何对应关系，判断哪些属性可比，并交付有证据依据的复核结果。
Spatial check|空间检查
Find overlap patterns and records that need review.|发现重叠关系和需要复核的记录。
Attribute readiness|属性比较准备度
Check fields, units and declared meanings.|检查字段、单位和声明含义。
Evidence delivery|证据交付
Record decisions, reopen a project, export review layers.|记录决定，重新打开项目，导出复核图层。
Import my two datasets →|导入自己的两份数据 →
Try synthetic example (no files) →|试用合成示例（无需数据） →
Polygon / MultiPolygon inputs only. No automatic entity identity or verified missing-data claim.|仅支持多边形 / 多部件多边形。不自动认定实体身份，也不据此断言数据缺失。
When is this useful?|什么情况下适合使用？
Use it for|适用场景
Comparing two polygon inventories in the same area, e.g. building footprints, before integrating or interpreting them.|合并或分析同一区域内两份多边形清单（如建筑轮廓）之前，先检查空间对应与可比性。
What it gives you|获得什么
A recorded review of spatial candidates, field readiness and unresolved cases, with source-bound project and GIS exports.|带源数据绑定的复核项目与 GIS 导出，记录空间候选、属性准备度及待调查案例。
Why not QGIS or code?|为什么不用 QGIS 或代码？
QGIS, scripts and Codex can perform these calculations. This workbench packages the review steps, decisions and reproducible evidence in one place. It does not replace them.|QGIS、脚本或 Codex 都能完成这些计算。本工具将检查步骤、人工决定和可复现证据集中整理，而非取代它们。
Not for|不适用场景
General GIS editing, automatic entity matching or proving that a source is complete. Compare declared definitions; do not infer identity or accuracy from overlap.|通用 GIS 编辑、自动实体匹配或证明数据源完整性。比较已声明的定义，不从重叠推断身份或准确率。
Open both polygon layers, then click Check spatial correspondence.|打开两份多边形图层，再点击检查空间对应关系。
0 review cues does not prove that the datasets are equivalent.|0 条复核线索不证明两份数据等价。
Candidate groups are not confirmed matches.|候选分组不是已确认匹配。
Spatial cues include unresolved geometry relationships; no-candidate records are a subset, not known errors.|空间线索包括需调查的几何关系；无候选记录是其子集，不是已确认错误。
Review status is recorded manually and does not prove correctness.|复核状态由人工记录，不证明结果正确。
Geometry-only mode · Attributes not compared.|仅几何模式 · 尚未比较属性。
Threshold correspondence proportions are not entity match accuracy. No-candidate records are not proof of missing data.|达到阈值的空间对应比例不等于实体匹配准确率。无候选记录不证明数据缺失。
Review a selected case|复核选中案例
No open case. Check the study area or scope.|没有可复核案例。请检查研究区域或筛选范围。
Historical evidence only. Rebind the original sources or recompute before reviewing.|仅历史证据。复核前请重新绑定原始数据或重新计算。
Inspect candidate coverage before comparing attribute values.|比较属性值前，先检查候选覆盖情况。
Review unresolved geometry first. Then confirm field definitions before attribute comparison.|先复核未解决的几何关系，再确认字段定义后比较属性。
Open candidate details and record what still needs investigation.|打开候选证据并记录仍需调查的问题。
Check attribute readiness, or save the review and export evidence for follow-up.|检查属性准备度，或保存复核并导出证据以便后续调查。
Review a selected case, or check attribute readiness. No spatial cues does not prove equivalence.|复核选中案例，或检查属性准备度。无空间线索不证明数据等价。
Open review cues|打开空间复核线索
Review current case|复核当前案例
Review setup|查看复核设置
All sources|所有数据源
Missing field|字段缺失
AOI CRS axis units could not be determined.|无法确定 AOI 坐标参考系的轴单位。
AOI geometry is empty.|AOI 几何为空。
AOI polygon has no rings.|AOI 多边形不含有效环。
AOI polygon contains an unclosed or degenerate ring.|AOI 多边形含未闭合或退化的环。
AOI coordinate must have at least X and Y.|AOI 坐标至少需要 X 与 Y。
AOI contains non-finite coordinates.|AOI 包含非有限坐标。
AOI must be a Polygon or MultiPolygon GeoJSON geometry.|AOI 必须为 Polygon 或 MultiPolygon GeoJSON 几何。
AOI geometry could not be parsed.|无法解析 AOI 几何。
AOI geometry has zero area.|AOI 几何面积为零。
Unsupported AOI mode.|不支持的 AOI 模式。
AOI geometry must be valid and have positive area.|AOI 几何必须有效且面积大于零。
AOI GeoJSON must be non-empty and under 8 MiB.|AOI GeoJSON 不得为空，且应小于 8 MiB。
AOI file is not valid JSON.|AOI 文件不是有效 JSON。
Expected a GeoJSON FeatureCollection, Feature, or Polygon/MultiPolygon.|需要 GeoJSON FeatureCollection、Feature 或 Polygon/MultiPolygon。
AOI GeoJSON contains no features.|AOI GeoJSON 无要素。
Combined AOI polygon is invalid or empty.|合并后的 AOI 多边形无效或为空。
AOI CRS declaration could not be resolved. Confirm an explicit EPSG code.|无法解析 AOI CRS 声明。请确认明确的 EPSG 编码。
AOI coordinates are outside RFC 7946 longitude/latitude bounds. Provide an explicit EPSG code.|AOI 坐标超出 RFC 7946 经纬度范围。请提供明确 EPSG 编码。
Map AOI rectangle requires four finite coordinates.|地图 AOI 矩形需要四个有限坐标。
Map AOI rectangle must have positive width and height.|地图 AOI 矩形宽度和高度必须大于零。
Map AOI rectangle could not be projected to a valid WGS84 polygon.|地图 AOI 矩形无法投影为有效 WGS84 多边形。
Invalid AOI configuration structure.|无效 AOI 配置结构。
Invalid AOI mode.|无效 AOI 模式。
AOI source_name is required.|需要 AOI 数据源名称（source_name）。
Unsupported AOI admission rule.|不支持的 AOI 纳入规则。
Invalid or unsupported AOI CRS.|无效或不支持的 AOI CRS。
AOI CRS units do not match declared CRS.|AOI CRS 单位与声明 CRS 不一致。
AOI SHA-256 does not match geometry, CRS, and admission rule.|AOI SHA-256 与几何、CRS 和纳入规则不一致。
AOI geometry could not be projected to a valid positive-area polygon in analysis CRS.|AOI 几何无法投影为分析 CRS 中有效且面积大于零的多边形。
Open a fresh tab for the example|请使用新的浏览器标签页打开示例
Choose a GeoJSON AOI file|请选择 GeoJSON AOI 文件
Stale snapshot|快照已失效
Stale snapshot: configuration does not match active snapshot|快照已失效：配置与当前快照不一致
Reduce scope for project reopen|请缩小范围后重新打开项目
Generic research is local only|通用研究仅支持本地操作
Both scopes required|需要设置两个图层的范围
Invalid spatial scope|无效空间范围
Expected explicit spatial thresholds|需要明确空间阈值
Invalid spatial thresholds|无效空间阈值
Explicit mapping/2 and spatial configuration required|需要明确 mapping/2 和空间配置
Rebuild the changed draft before review|复核前请重新构建修改后的草稿
Duplicate mapping ID or stale revision|映射 ID 重复或版本已失效
Unknown or stale field|未知字段或字段已失效
Method incompatible with declared type|方法与声明类型不兼容
Compatibility needs explicit user provenance|可比性需要明确的用户来源依据
Only numeric quantities accept unit declarations|只有数值量支持单位声明
Missing unit|缺失单位
Inconsistent unit status|单位状态不一致
Unexpected units|非预期单位
Numeric options require numeric method|数值选项需要数值比较方法
Tolerance requires matching numeric units|容差需要匹配的数值单位
Generic mappings require generic_spatial mode|通用映射要求 generic_spatial 模式
Exact profiling exceeds two million cells per layer. Reduce scope.|精确概况超过每图层两百万单元限制，请缩小范围。
Conflicting profile declarations for one field|单个字段存在互相冲突的概况声明
Export scope must be 'all' or 'filtered'.|导出范围必须为全部或当前筛选。
Filtered export requires an explicit list of case IDs.|筛选导出需要明确的案例 ID 列表。
Export filter references unknown case IDs.|导出筛选包含未知案例 ID。
`.trim().split("\n").map(line => line.split("|"));
  const dictionary = new Map(pairs);
  const codeLabels = {
    no_corresponding_field:"无对应字段", unit_unknown:"单位未知", unit_not_in_registry:"单位不在注册表中",
    unit_incompatible:"单位不兼容", tolerance_unit_incompatible:"容差单位不兼容", unit_dimension_mismatch:"单位量纲不匹配", tolerance_unit_not_in_registry:"容差单位不在注册表中", tolerance_dimension_mismatch:"容差量纲不匹配", mixed_numeric_strings:"混合数值字符串", type_mismatch:"类型不匹配",
    all_missing_in_1to1:"一对一候选均缺失", zero_one_to_one_candidates:"无独立一对一候选", semantic_incompatible:"语义不兼容",
    taxonomy_unverified:"分类体系未验证", definition_or_conditions_unverified:"定义或条件未验证", spatial_object_or_aggregation_unverified:"空间对象或聚合方式未验证",
    temporal_basis_unverified:"时间基准未验证", mapping_excluded:"映射已排除", mapping_pending:"映射待确认", observe_method_only:"仅观察方式",
    pending_pairing:"待配对确认", missing_field:"字段或值缺失", incompatible:"不兼容", observe_only:"仅观察", needs_definition:"需补充定义", conditionally_comparable:"有条件可比",
    valid:"有效", invalid:"无效", missing:"缺失", null:"空值", blank:"空白", absent:"字段不存在", nonfinite:"非有限值", unknown_mixed:"未知或混合", outside_aoi:"AOI 外", scope:"超出筛选范围",
    explicit:"指定区域", all_sources:"所有数据源", all:"全部", finite:"有限值", zero_reference:"基准值为零", zero_primary:"主图层基准值为零", zero_basis_unverified:"零值基准未验证", higher:"更高", lower:"更低", greater:"大于", less:"小于", equal:"相等", non_comparable_geometry:"几何关系不可直接比较", compatibility_unverified:"可比性未验证", missing_value:"值缺失",
    project:"项目", markdown:"Markdown 报告", evidence:"证据 JSON", gpkg:"GeoPackage", csv_features:"要素 CSV", csv_pairs:"候选对 CSV", filtered:"当前筛选案例",
    Pending:"待确认", "Pending pairing":"待确认配对", "Missing field / values":"字段或值缺失", Incompatible:"不兼容", "Observe only":"仅观察", "Needs definition":"需补充定义", "Conditionally comparable":"有条件可比",
  };
  function code(value) { const key=String(value); return dictionary.get(key) ?? codeLabels[key] ?? codeLabels[key.replaceAll(" ","_")] ?? key; }
  // Match trusted, fully controlled UI sentences; capture variable data rather than
  // performing global word substitutions on a raw field name or category.
  const rules = [
    [/^([\d]+) cases \((\d+) candidate groups · (\d+) unpaired records\)$/,(_,a,b,c)=>`${a} 个案例（${b} 个候选分组 · ${c} 个无候选）`],
    [/^(\d+) of (\d+) cases$/,(_,a,b)=>`${a} / ${b} 个案例`],
    [/^(\d+) cases$/,(_,a)=>`${a} 个案例`],
    [/^(\d+)–(\d+) of (\d+)$/,(_,a,b,c)=>`${a}–${b} / ${c}`],
    [/^Selected case (.*) is excluded by the current filter\.$/,(_,a)=>`当前筛选不包含已选案例 ${a}。`],
    [/^Quality summary · (\d+) candidate (?:components|groups) · (\d+) (?:no candidate|no-candidate records)$/,(_,a,b)=>`质量摘要 · ${a} 个候选分组 · ${b} 个无候选`],
    [/^Quality summary · (\d+) cases$/,(_,a)=>`质量摘要 · ${a} 个案例`],
    [/^Snapshot · (.*)$/,(_,a)=>`快照 · ${a}`],
    [/^Historical · (.*)$/,(_,a)=>`历史 · ${code(a)}`],
    [/^Historical only · (.*) · recompute before review or export$/,(_,a)=>`仅历史记录 · ${code(a)} · 复核或导出前请重新计算`],
    [/^Historical only · (.*) · Import both original layers and rebind$/,(_,a)=>`仅历史记录 · ${code(a)} · 导入两个原始图层并重新绑定`],
    [/^Attribute readiness · Stale preflight \((.*)\)$/,(_,a)=>`属性比较准备度 · 预检已失效（${code(a)}）`],
    [/^Stale preflight \((.*)\) · recompute before relying on readiness counts$/,(_,a)=>`预检已失效（${code(a)}）· 重新计算后方可使用准备度计数`],
    [/^Attribute readiness · 0 comparable · N\/A$/,()=>`属性比较准备度 · 0 项可比 · 不适用`],
    [/^Attribute readiness · (\d+) conditionally comparable \((\d+) evals\)$/,(_,a,b)=>`属性比较准备度 · ${a} 个有条件可比映射（${b} 次评估）`],
    [/^Configured mappings \((\d+)\)$/,(_,a)=>`已配置映射（${a}）`],
    [/^Candidate field suggestions \((\d+) · advisory only\)$/,(_,a)=>`候选字段建议（${a} 项 · 仅供参考）`],
    [/^(Primary|Comparison) fields \((\d+) · AOI\/scope aware\)$/,(_,a,b)=>`${code(a)}字段（${b} 个 · 按 AOI/范围统计）`],
    [/^(\d+) present · (\d+) missing · (\d+) invalid$/,(_,a,b,c)=>`${a} 个有效值 · ${b} 个缺失 · ${c} 个无效`],
    [/^\[(.*), (.*)\] \(med (.*)\)$/,(_,a,b,c)=>`[${a}, ${b}]（中位值 ${c}）`],
    [/^(.*) \(miss (\d+)\)$/,(_,a,b)=>`${a}（缺失 ${b}）`],
    [/^(\d+) primary · (\d+) comparison$/,(_,a,b)=>`${a} 个主图层要素 · ${b} 个对比图层要素`],
    [/^(\d+) accepted internal pair\(s\) · no single-pair IoU for this case\.$/,(_,a)=>`${a} 个通过阈值的组内候选对 · 本案例不能给出单对 IoU。`],
    [/^Bound to snapshot (.*) · Study area: (.*) · Preflight (.*)$/,(_,a,b,c)=>`绑定快照 ${a} · 研究区域：${code(b)} · 预检 ${c}`],
    [/^Denominators \(Full \/ In scope \/ 1:1\): Primary (.*) · Comparison (.*)$/,(_,a,b)=>`统计分母（全量 / 范围内 / 一对一）：主图层 ${a} · 对比图层 ${b}`],
    [/^Expected comparable in 1:1: (.*) \(present: (\d+) · missing: (\d+) · invalid: (\d+)(?: · overlap missing\+invalid: (\d+))?\)$/,(_,a,b,c,d,e)=>`预计一对一可比：${a}（可用：${b} · 缺失：${c} · 无效：${d}${e?` · 缺失和无效重叠：${e}`:""}）`],
    [/^Reasons: (.*)$/,(_,a)=>`原因：${a.split(", ").map(code).join("、")}`],
    [/^Basis: (.*) · Status: pending \/ unverified$/,(_,a)=>`依据：${a.split(", ").map(code).join("、")} · 状态：待确认 / 未验证`],
    [/^Complete user declaration terms: (.*), and explicit compatibility confirmation\.$/,(_,a)=>`补全用户声明：${a.split(", ").map(code).join("、")}，并明确确认可比性。`],
    [/^(\d+) 1:1 candidate\(s\) have missing on one side and invalid on the other \(counts overlap between missing and invalid\)\.$/,(_,a)=>`${a} 个一对一候选一方缺失、另一方无效（缺失和无效计数存在重叠）。`],
    [/^Method '(.*)' is observe-only in this release\.$/,(_,a)=>`当前版本方法 ${code(a)} 仅支持观察。`],
    [/^Needed evidence: (.*)$/,(_,a)=>`所需证据：${a.split(" | ").map(translate).join("；")}`],
    [/^AOI validated \((.*)\) · click Compare candidates to apply$/,(_,a)=>`AOI 已验证（${a}）· 点击比较候选项以应用`],
    [/^Synthetic · (canopy\d+\.geojson)$/,(_,a)=>`合成数据 · ${a}`],
    [/^Added pending draft (.*) · unconfirmed & unverified$/,(_,a)=>`已添加待确认草稿 ${a} · 未确认且未验证`],
    [/^You have (\d+) unsaved reviews?\. (.*)$/,(_,a,b)=>`您有 ${a} 条未保存的复核记录。${translate(b)}`],
    [/^Scope: (Current filtered cases|All cases) · (\d+) cases \((\d+) primary · (\d+) comparison features\)$/,(_,a,b,c,d)=>`范围：${code(a)} · ${b} 个案例（${c} 个主图层要素 · ${d} 个对比图层要素）`],
    [/^(\d+) of (\d+) pos-area \((\d+) raw\)$/,(_,a,b,c)=>`${a} / ${b} 个正面积相交（原始相交 ${c}）`],
    [/^(\d+) \(Primary (\d+) · Comp (\d+)\)$/,(_,a,b,c)=>`${a}（主图层 ${b} · 对比图层 ${c}）`],
    [/^(\d+) \((\d+) weak 1:1 · (\d+) competing\)$/,(_,a,b,c)=>`${a}（${b} 个弱重叠一对一 · ${c} 个竞争）`],
    [/^Attribute comparison: (\d+) comparable of (\d+) evaluations · disagreements (\d+) \((.*)\)\.$/,(_,a,b,c,d)=>`属性比较：${a} / ${b} 项可比 · ${c} 项差异（${d==="N/A"?"不适用":d}）。`],
    [/^AOI geometry is invalid \((.*)\)\. Repair it before import\.$/,(_,a)=>`AOI 几何无效（${a}）。请修复后导入。`],
    [/^AOI GeoJSON exceeds the (\d+)-feature limit\.$/,(_,a)=>`AOI GeoJSON 超过 ${a} 个要素限制。`],
    [/^AOI entry (\d+) is not a GeoJSON Feature\.$/,(_,a)=>`AOI 第 ${a} 项不是 GeoJSON Feature。`],
    [/^Unit \((.*)\) is outside the controlled metric\/1 unit registry\.$/,(_,a)=>`单位（${a}）不在受控 metric/1 单位表中。`],
    [/^Incompatible dimensions: (.*) vs (.*)\.$/,(_,a,b)=>`量纲不兼容：${a} 与 ${b}。`],
    [/^Primary \((.*)\) and comparison \((.*)\) units are compatible \((.*)\), but tolerance unit (.*)\.$/,(_,a,b,c,d)=>`主图层单位（${a}）与对比图层单位（${b}）兼容（${c}），但容差单位 ${d}。`],
    [/^Controlled registry: (.*)$/,(_,a)=>`受控单位换算：${a}`],
    [/^Local (\w+) downloaded · full evidence$/,(_,a)=>`已下载本地${code(a)} · 完整证据`],
    [/^Local (\w+) downloaded · (\w+) \((\d+) cases · (\d+) primary · (\d+) comparison · (\d+)\/(\d+) threshold\/intersecting pairs(?: · (\d+) cross-scope edge\(s\) excluded)?\)$/,(_,a,b,c,d,e,f,g,h)=>`已下载${code(a)} · ${code(b)}（${c} 个案例 · ${d} 个主图层 · ${e} 个对比图层 · ${f}/${g} 个阈值候选/相交对${h?` · 排除 ${h} 条跨范围关系`:""}）`],
    [/^(Within|Outside) ±(.*)$/,(_,a,b)=>`${a==="Within"?"容差以内":"超出容差"} ±${b}`],
  ];
  function translate(value) {
    const str=String(value), trimmed=str.trim();
    if (!trimmed) return str;
    if (dictionary.has(trimmed)) return str.replace(trimmed,dictionary.get(trimmed));
    // Normalise multiple whitespace in static navigation labels only.
    const nav=/^([1-4])\s+(Import|Explore|Compare|Deliver)$/.exec(trimmed);
    if(nav) return nav[1]+"   "+({Import:"导入",Explore:"探索",Compare:"比较",Deliver:"交付"}[nav[2]]);
    for (const [pattern,fn] of rules) { const m=pattern.exec(trimmed); if (m) return str.replace(trimmed,fn(...m)); }
    if (codeLabels[trimmed]) return str.replace(trimmed,codeLabels[trimmed]);
    return str;
  }
  let locale="en";
  try { if((localStorage.getItem("gis-copilot-language")||localStorage.getItem("gis-point-language")||localStorage.getItem("gis-area-language"))==="zh-CN") locale="zh-CN";localStorage.setItem("gis-copilot-language",locale); } catch (_) {}
  const textBindings=new WeakMap(), attributeBindings=new WeakMap();
  function pair(en, zh) { return {en:String(en),zh:String(zh)}; }
  function record(value) { return value && typeof value==="object" && "en" in value ? value : pair(value,translate(value)); }
  function rendered(binding) { return locale==="zh-CN"?binding.zh:binding.en; }
  function bind(node, value) { const b=record(value);textBindings.set(node,b);node.nodeValue=rendered(b);return node; }
  function append(element, value) { const n=document.createTextNode("");element.append(n);return bind(n,value); }
  function set(element,value) { element.replaceChildren();return append(element,value); }
  function attr(element,name,value) {
    const b=record(value), map=attributeBindings.get(element)||new Map();map.set(name,b);attributeBindings.set(element,map);
    element.setAttribute(name,rendered(b));
  }
  function apply() {
    document.documentElement.lang=locale;
    const walker=document.createTreeWalker(document.documentElement,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()) { const n=walker.currentNode,b=textBindings.get(n);if(b)n.nodeValue=rendered(b); }
    for(const element of document.querySelectorAll("*")) {const m=attributeBindings.get(element);if(m)for(const [name,b] of m)element.setAttribute(name,rendered(b));}
    document.getElementById("language").value=locale;
  }
  function init() {
    // HTML is static at this point; only predeclared UI text/attributes are bound.
    const walker=document.createTreeWalker(document.documentElement,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()) {const n=walker.currentNode;if(n.nodeValue.trim()&&!n.parentElement.closest("script,style,#language"))bind(n,n.nodeValue);}
    for(const el of document.querySelectorAll("[aria-label],[placeholder],[title]"))for(const name of ["aria-label","placeholder","title"])if(el.hasAttribute(name))attr(el,name,el.getAttribute(name));
    const select=document.getElementById("language");select.value=locale;
    select.addEventListener("change",()=>{locale=select.value==="zh-CN"?"zh-CN":"en";try{localStorage.setItem("gis-copilot-language",locale);}catch(_){}apply();});
    apply();
  }
  return {init,pair,translate,code,set,append,attr};
})();
I18N.init();
