# Evidence-aware GIS Copilot

[English](README.md) · [简体中文](README.zh-CN.md)

## P12 候选版：启动研究工作台

本独立安全修复候选使用默认 Inspector 启动器离线运行，AI 预算为零。打开终端打印的 **/home** 地址（根路径也进入新版功能目录）。可直接运行无需原始数据的虚构教学案例；真实 Flensburg 同源案例需[准备冻结数据](inspector/public-case-inputs.html)。旧版工作台保留 `/legacy` 或 `-Mode Release` 入口。[启动说明](INSPECTOR_QUICKSTART.md)。下方保留 main 上早期预览图库与视频，并非本候选版本录屏。

**面向空间数据质量检查与可复现证据复核的本地 GIS 工作台。**

导入两份空间数据，检查空间关系与属性可比性，在地图上复核有歧义的案例，交付带有来源、方法和人工判断证据的结果。

[当前开发预览](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19) · [三方技术对照报告](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_REPORT.md) · [稳定版 V1.0 指南](QUICKSTART.md)

> **开发状态：** 下列四种复核模式已在独立开发候选（`b51b1cf`）实现并通过技术验收，尚未合并至稳定版 `main` 或作为新版本发布。当前不提供公网托管应用，真实专业用户人工验收仍待完成。

[![观看 68 秒真实 GIS Copilot 操作演示](media/review-preview/product-demo-cover.png)](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/main/media/review-preview/product-demo.mp4)

**[观看 68 秒产品演示](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/main/media/review-preview/product-demo.mp4)** · [打开或下载 MP4](https://raw.githubusercontent.com/superdogdoghead/evidence-aware-gis-copilot/main/media/review-preview/product-demo.mp4)（1080p，3.29 MB，英文字幕，无音轨）。基于开发候选真实界面录制，使用内置合成和标明来源的公共数据，不是效果图或真人效率研究。

## 四种分析任务，一套复核流程

| 工作区 | 解决什么问题 | 交付结果 |
| --- | --- | --- |
| [面面比较](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19) · `/generic` | 哪些地物重叠？哪些属性与单位可比？哪些一对多或缺失需要人工复核？ | 复核、项目、Markdown、CSV/JSON、GeoPackage |
| [点面匹配审核](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/POINT_REVIEW.md) · `/point-review` | 点位是否严格位于面内、边界上、有多个候选归属或仅在指定半径内接近？ | 复核项目、GeoPackage 候选几何与关系边、CSV/JSON |
| [面积加权分配](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/AREA_ALLOCATION.md) · `/area-allocation` | 可加总的区域统计量如何估计分配？哪些未覆盖余量保留？ | 项目、源/目标 GIS 图层、贡献关系、余量、CSV/JSON |
| [经复核的属性迁移](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/ATTRIBUTE_TRANSFER_V1.md) · `/attribute-transfer` | 在核对语义、空间归属和可选稳定 ID 后，哪些点观测可支持目标面属性？ | 人工决策、独立新增字段的 GeoJSON、CSV/JSON |

**检查 → 地图复核 → 保存 → 验证原始输入重开 → 交付。** 改变输入或分析配置会使旧结果无法作为当前结果导出；重新计算后才能交付。项目绑定证据与原始输入以恢复备注和决策，GeoPackage 保留稳定关系键和审核元数据。各模式的导出格式有所不同。界面中英双语，已测试复核流程外部 API 调用为零。

### 实际界面图集

<details open><summary>点面匹配审核 · 公开纽约样例</summary>

![真实点面审核：102 个公开纽约代表点、39 个建筑面，47 个内部候选与55个无候选](media/review-preview/point-review.png)

*开发候选实际界面（非效果图）。来源：纽约市 OTI [建筑足迹](https://data.cityofnewyork.us/d/5zhs-2jue)；© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL 1.0。绿色表示空间候选，不代表确认建筑身份。*

</details>

<details><summary>面面比较 · 合成森林样例</summary>

![真实面面比较工作台，四个合成案例和选中重叠面](media/review-preview/polygon-review.png)

*内置合成示例；先复核空间候选关系和异常，再比较属性。*

</details>

<details><summary>面积分配 · 公开 Census 样例</summary>

![真实面积分配图与源总量、分配估计、未覆盖余量、守恒检查](media/review-preview/area-review.png)

*美国 Census Bureau Census 2020 TIGERweb。分配人口是均匀面积模型估计，不是目标区实测人口。*

</details>

<details><summary>属性迁移 · 合成冲突复核</summary>

![真实属性迁移工作台，显示冲突与人工保留未决的记录](media/review-preview/attribute-transfer.png)

*内置合成数据；冲突值明确保留未决，不自动任选。*

</details>

<details><summary>项目恢复和 GeoPackage 交付 · 实测公开数据</summary>

![真实项目验证重开和原生 GIS 下载](media/review-preview/point-reopened.png)

*纽约市 OTI 建筑足迹和 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)。实际项目验证重开和 GeoPackage 交付绑定至原始输入。*

</details>

## 实测证据

在真实 Copilot 浏览器、独立 Python 实现和 QGIS 3.40.6 Processing 中执行两项相同的公共数据任务。

- **纽约点面审核：** 102 个 OSM 代表点、39 个纽约市官方建筑面。三方均获得 47 个唯一内部候选；指定 25 m 半径时均保留 80 条候选关系边。这不是对建筑真实身份的判定。
- **美国 Census 面积分配：** 2 个源统计区、4 个目标投票区、7 条正面积贡献关系。源总量 8,415 = 估计分配 5,683.724 + 未覆盖余量 2,731.276（展示舍入值），不代表目标区实测人口。
- 三方候选、状态、关系记录一致，数值结果符合预设容差。Copilot 实测保存重开、恢复备注与选中状态，复现 JSON/CSV 和 GeoPackage 业务表，六次刻意错源重绑定均被拒绝。

**开发候选通过 107 项自动化测试。** [对照协议](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_PROTOCOL.md) · [完整报告](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_REPORT.md) · [复现脚本](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/a769c7d92bb1594eb1e0613ee1493d853d79068c) · [原生 GIS 交付核验](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/POINT_AREA_GIS_DELIVERY.md)

这证明固定样本上的技术一致性，不证明 Copilot 比 QGIS 或 Python 更快、更准或更全面。QGIS Processing 已实跑，QGIS 桌面 GUI 与真人效率对照尚未完成。成熟 GIS 都可以实现空间计算，本项目关注范围明确、集成化的证据复核及复现交付。

## 本地运行

Windows、Python 3.12、PowerShell 7，在自己选择的项目目录中启动；8783 被占用时选择其他空闲端口。

```powershell
# In your chosen project directory (for example, on D:)
git clone --branch feat/gc-inspector-point-area-gis-delivery-1 https://github.com/superdogdoghead/evidence-aware-gis-copilot.git gis-review
cd gis-review
git checkout --detach b51b1cf2fe7a846a216cd8bc520b9a8b88faec19
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-generic.txt
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Port 8783 -Budget 0
```

启动后在**自己电脑**的浏览器打开：

- [面面比较](http://127.0.0.1:8783/generic) · [点面审核](http://127.0.0.1:8783/point-review)
- [面积分配](http://127.0.0.1:8783/area-allocation) · [属性迁移](http://127.0.0.1:8783/attribute-transfer)

先打开内置合成示例；安装依赖后无需额外数据和 API 密钥。使用语言控件切换中英文，保持终端运行。上述地址是本机回环地址，不是公网在线演示。

## 科学与隐私边界

- 面重叠、邻近点仅提供候选证据，不等于真实对象归属。缺失、冲突、不兼容属性应保留未决。
- 统计格网中心点不是实体观测。面积分配要求合法源区面及可加总属性；面积均匀是假设，不能把估计结果伪装成真实目标属性。
- 属性迁移需要语义确认和人工决策，独立新增字段，不覆盖原数据；未决为 null。[同源纽约受控验证](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/ATTRIBUTE_TRANSFER_V1.md) 中 32 个接受的隐藏记录值恢复一致、7 个保持未决；不是独立测得的建筑年代精度。
- 在本地完成复核，不自动上传几何。项目及导出可能含源记录和备注，外发前须检查。证据哈希可核对复现一致性，不是身份真实性证明。

## 稳定版及之前的研究案例

[旧版图解及详细研究案例](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/409fafaace09f0922d822b5f4a2915bc356499dc/README.zh-CN.md)（历史文档）。

`main` 中保留 V1.0 原工作台，支持区域面数据、框选、测距、相交、分类占比、排名以及项目和 HTML/CSV/JSON 导出。可选 DeepSeek 规划须批准确切请求，GIS 运算本地执行。

![原稳定版合成示例的真实工作台](media/fictional-workbench.png)

[稳定版指南](QUICKSTART.md) · [架构](ARCHITECTURE.md) · [历史评估](EVALUATION.md) · [研究案例数据与复现](demo/DATA_SETUP.md) · [合成报告](demo/fictional-research-report.html)

弗伦斯堡热需求、北京 CMAB/OSM 建筑数据及纽约 Red Hook 洪泛区筛查均保留其历史研究范围与数据许可，不应理解为真实世界真值的独立验证。

## 许可及署名

应用代码采用 MIT；数据、截图另有许可。公共对照使用 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)（ODbL 1.0）、[纽约市 Office of Technology and Innovation 建筑足迹](https://data.cityofnewyork.us/d/5zhs-2jue) 和 [U.S. Census Bureau Census 2020 TIGERweb](https://www.census.gov/about/policies/citation.html)。历史 CMAB 研究输入应署名其作者并遵循相关权限。原始公共对照数据与私人研究记录均未打包入仓库。[完整许可说明](LICENSING.md)。
