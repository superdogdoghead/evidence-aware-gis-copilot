# Evidence-aware GIS Copilot

[English](README.md) · [简体中文](README.zh-CN.md)

**对比两份面数据，在地图上查看差异，保存每次复核所依据的证据。**

|工作区|能完成的工作|当前边界|
|---|---|---|
|稳定版 · main|框选、测距、图层相交、分类占比和数值排名，导出 HTML、CSV 或 JSON。|可选 DeepSeek 经批准生成计划，GIS 计算在本地执行。|
|[检查器预览版](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/8d4cde484c6520eda30baa02ca323608acec8d84)|字段配对、单位换算、重叠检查、人工复核，导出 Markdown 和精确 JSON。|通用模式没有外部 AI 解释，跨领域流程仅用合成数据验证。|

## 森林清查示例

![原始读数、换算差值与容差](media/forest-inspector.png)

主数据记录 **12 米**，对照数据记录 **1,220 厘米**。换算后对照值高 **0.20 米**，刚好落在含边界的容差内。切换样地可以查看缺失值和一对多重叠为什么无法直接计算差值。

**研究限制** · 仅支持 Polygon 和 MultiPolygon。重叠只能提示候选关系，测量定义、日期和分类口径仍需人工核实。当前不自动认定分类等价，不聚合复杂匹配，也不能凭数值差异判断真实变化。重开项目需保留两份原文件。

<details><summary>本地运行预览版 · Windows 与 Python 3.12</summary>

```powershell
git clone --branch feat/gc-inspector-generic-research-workspace-1 https://github.com/superdogdoghead/evidence-aware-gis-copilot.git gis-preview
cd gis-preview
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-generic.txt
.venv/Scripts/python.exe -B inspector_bridge.py --port 8783 --budget 0
```

[http://127.0.0.1:8783/generic](http://127.0.0.1:8783/generic) → **Explore forest example**

</details>

## 预览版图解

### 1 · 打开研究项目

选择两个面数据文件，或点击 **Explore forest example** 加载下图中的合成样地。

![本地导入和示例入口](media/inspector/start.png)

### 2 · 检查字段和计量单位

左栏将 `canopy_m` 与 `height_cm` 配对。右栏可以检查缺失记录，再确认单位和测量定义。

![字段配对与数据分布](media/inspector/fields.png)

### 3 · 为什么四个样地只有两个能计算差值？

C0001 和 C0004 可以逐一比较。C0002 缺少测量值。C0003 在另一份清查数据里对应两个面。

| 可比较 | 缺失值 | 一对多 |
|---|---|---|
| ![C0001](media/inspector/match.png) | ![C0002](media/inspector/missing.png) | ![C0003](media/inspector/split.png) |

**放大 C0003。** 蓝色虚线把同一样地分成两块。当前没有约定如何合并这两条记录，因此检查器保留空间关系，暂不计算差值。

<p align="center"><img src="media/inspector/map.png" width="460" alt="C0003"></p>

### 4 · 记录复核意见并导出

把待核实的样地标为 **Needs investigation**，在右栏写下原因。左栏可以保存项目、下载 Markdown 报告或导出 JSON 证据。两份导出引用同一份快照。

![本地导出与复核记录](media/inspector/delivery.png)

## 稳定版工作台

Evidence-aware GIS Copilot 是一款以本地运行优先的空间研究工作台。可选的 DeepSeek 规划器将自然语言问题转换为结构化分析计划。每次外发请求都须先审阅确切内容再批准，几何与原始记录始终留在本机。工作台校验计划，并在本地执行确定性 GIS 运算。结论引用已保存的数据来源、计算方法和结果。项目文件与 HTML、CSV、JSON 导出支持研究复核和复现。离线模式使用确定性的本地规划规则。

![实际工作台中的合成双图层对比](media/fictional-workbench.png)

*公开候选包首页使用随包合成图层和 Local rules。真实城市截图和报告保留供作者本地验收。*

## 技术能力

- 导入区域多边形 GeoJSON 和 GeoPackage，检查属性并审阅字段映射。
- 支持矩形选择、点到多边形距离分析，以及在共同投影坐标系中执行双图层相交。
- 比较原始类别占比，并在已保存的分组内按数值派生排名。
- 追溯结论的数据源、记录纳入规则和冻结结果。本地保存项目，导出 HTML、CSV 和 JSON。

## 三个真实场景

| 场景 | 数据和问题 | 经核验的结果与适用范围 |
| --- | --- | --- |
| **弗伦斯堡 · 建筑能源分析** | 使用住宅足迹和论文研究得到的年度热需求模型估算，比较 Existing、Usual、Advanced 三种情景。 | 本地图集使用统一色阶比较三种模型情景，并单列缺失值。研究输入须获得相应许可后使用。 |
| **北京 · 跨源空间数据分析** | 以 CMAB 为主图层、OpenStreetMap 为参考图层，比较相交组和不相交组的原始 `Function` 类别占比。 | CMAB 有 179 条相交、1,961 条不相交记录。`Residence` 占比分别为 74.86% 和 32.48%，差异为 +42.38 个百分点。结果适用于本次导入的图层。覆盖率和实体对应需要单独核验。 |
| **纽约 · 城市洪泛区暴露筛查** | 使用 Red Hook 的纽约市官方建筑足迹与 2050 年代洪泛区，比较两组足迹的数据采集方式。 | 1,197 条足迹与场景边界接触或重叠，151 条不相交。相交组的 `Other (Manual)` 占比约高出 10.74 个百分点（24.64% 对 13.91%）。派生排名使用以英尺为单位的有效正屋顶高度。结论限于与指定场景的空间关系。 |

[打开合成示例报告（英文）](demo/fictional-research-report.html) · [数据获取与复现指南（英文）](demo/DATA_SETUP.md)

## 导入自己的 GIS 数据

导入有地理参考的面要素 GeoJSON 或 GeoPackage，然后检查源坐标系和属性。在 **Map background** 中导入随包的虚构示例，或选择兼容的 WGS 84 道路与水系 GeoJSON。工作台将背景投影到当前分析视图的坐标系。自定义背景只在当前会话和当前主图层中显示。项目与报告继续保留分析地图。 [本地地图背景操作（英文）](QUICKSTART.md#bring-your-own-map-context)

## 系统架构

![GIS Copilot](media/architecture.svg)

问题由本地规则或可选的 DeepSeek 规划器转换为计划。工作台依据实际图层和选区做校验，由本地 GIS 计算。Canvas 2D 地图、引用证据的追问和报告导出共用同一计算结果及其溯源记录。数据处理与计算使用 Python、GEOS、PROJ、SQLite 和 JavaScript。 [架构图与模块说明（英文）](ARCHITECTURE.md)

## 评估与局限

此前受控的 DeepSeek 评估包括矩形分组、距离筛选、复合排名、跨坐标系相交和基于证据的解释。历史北京试验曾在用户审批后取得真实模型计划，并经校验后在本地执行。本次英文截图使用 Local rules。独立参考计算核验了北京分组对比与排名、纽约分组数量与前十名。CMAB 字段解释评估中，7 条解释只有 2 条获得充分证据支持。工作台适用于范围明确的区域多边形分析。 [评估与历史证据（英文）](EVALUATION.md)

## 快速开始

在 Windows 上使用 Python 3.12 和 PowerShell 7，按说明安装依赖并运行 `Start-GIS-Copilot.ps1`。离线模式无需 API 密钥。打开合成示例项目，再重新导入其两份源 GeoJSON 即可恢复地图叠加结果。 [安装、启动和示例项目（英文）](QUICKSTART.md)

## 离线演示与可选实时 AI

**Offline Demo** 无需密钥或联网，使用本地规则规划、在本机运行 GIS。**Live AI Demo** 由作者配置 DeepSeek 密钥，用户审批预览请求后，工作台验证返回的计划。历史真实调用与未发送的英文预览分别记录。 [设置与审批说明（英文）](QUICKSTART.md#optional-live-ai-demo)

## 数据隐私与证据溯源

GIS 运算和报告生成均在本地进行。可选的实时规划需要审阅并逐次批准确切请求，其中包括问题、所需字段名及类型和分析范围。规划期间，几何、原始记录和计算结果留在本地。北京英文请求已完成预览，等待单独授权与审批。 [实时规划设置和审批（英文）](QUICKSTART.md#optional-live-ai-demo)

## 演示视频说明

英文录制指南提供三城作者验收版和可分享的合成演示方案，并标明各结果来源。 [录制指南（英文）](demo/VIDEO_RECORDING_GUIDE.md)

## 许可证与署名

纽约开放数据归纽约市发布。OpenStreetMap 数据遵循 ODbL，须署名 OpenStreetMap contributors。CMAB 研究数据应署名其作者。研究衍生数据和截图的使用取决于对应来源的许可。作者有权许可的应用源码采用 MIT。数据、图像和报告适用各自条款。本仓库发布的是 V1.0 作品集版本。 [许可证、署名与依赖（英文）](LICENSING.md)
