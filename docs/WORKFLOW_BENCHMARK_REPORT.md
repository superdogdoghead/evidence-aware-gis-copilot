# QGIS、独立 Python 与 GIS Copilot 同任务实测报告

**结论：两项公共数据任务的空间关系、分配结果和证据闭环通过技术对照；没有证据证明 Copilot 在算法、精度或人工效率上优于成熟 GIS。** 建议继续把产品定位为数据复核与证据交付工作台，而不是复制 QGIS 或增加普通空间算法。

日期：2026-12-29（北京时间）。产品基线是 GitHub `b51b1cf2fe7a846a216cd8bc520b9a8b88faec19`，Windows 测试本地提交 `06fbb407ae0614b620eabf8410778e6b75a370ae` 的树 `9fd306da2a755f51b2675d05e9bb959711e8cc78` 与远端基线完全相同。本评估分支不改产品算法、UI、原 Git 主线或正在用的实例。

## 1. 公平的任务和实测范围

协议先于执行写定：[WORKFLOW_BENCHMARK_PROTOCOL.md](WORKFLOW_BENCHMARK_PROTOCOL.md)。四份公共输入文件逐字节 SHA256 一致，Windows 和云端分别重新计算核对。

| 数据来源 | 记录数 | 语义及方法 |
|---|---:|---|
| © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) ODbL 1.0；[NYC OTI Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue) | 102 代表点 / 39 建筑面 | EPSG:4326 原生坐标覆盖与严格内部，0m 精确候选；未覆盖点才用局部 AEQD 25m 半径列出所有候选，不自动赋值，不将候选视为真实身份。 |
| U.S. Census Bureau Census 2020 TIGERweb， [来源署名指导](https://www.census.gov/about/policies/citation.html) | 2 Census Tracts / 4 Voting Districts | POP100 可加总人口计数，局部 LAEA，正面积交集/source area，保留未覆盖余量而不重归一。目标估计不是实测人口。 |

三种实际执行路径：

- **GIS Copilot**：Windows 11 / Python 3.12.10 / Chrome 159.0.8154.113，实际 Chromium 页面、每轮独立本地 Bridge 和独立浏览器 context（共享浏览器进程）。两项各 3 轮，导入、设定语义/规则、浏览地图关联、录入预定备注、下载 GPKG/JSON/CSV/项目、重新绑定并验证恢复，实际蛇形失败测试。外部请求/模型调用/浏览器异常均为 0。
- **独立 Python**：Windows，Python 3.12.10 / Shapely 2.2.0 / pyproj 3.8.0 / pyogrio 0.13.0 / GDAL 3.12.4；独立暴力几何谓词、距离、投影和交集计算，未调用 Copilot 算法或导出代码。3 个新进程，各自同时计算 A0、A25、B，写出 CSV/JSON/GPKG 与文件字节SHA绑定的复核清单；第二三轮使用第一轮清单重新验证。实际 GDAL named layers 读回 9 包共 27 层，备注保存。原始文件仅添加空格（内容不变但字节不同）后该独立清单拒绝恢复，证明文件字节绑定，不等同 Copilot 规范化数据绑定。未在此独立脚本完整复现产品全部 invalid/mixed-CRS 检查。
- **真实 QGIS 3.40.6-Bratislava**：云端预装 QGIS Python/Processing，以真正的 `native:joinattributesbylocation`（一对多 intersects 后 `QgsGeometry.contains` 分类）、`native:reprojectlayer` 和 `native:intersection`，以及全半径 `QgsGeometry.distance` 实现规则。不以 GDAL 替代 QGIS。3 次执行均实际写出 GPKG 和 QGZ，以新 QgsProject 重开并核图层数量及测试备注。QGIS 0m 的 GPKG 47 条边；25m 的 80 条边保存于 CSV，不是相同筛选语义的完整 GPKG；备注是固定测试键上的通用 `Benchmark review note`，并非协议指定完整句。尝试 QGIS 桌面 GUI 时云端没有 DISPLAY/Xvfb，离屏启动失败并发生 signal 11，**GUI 实际交互与截图没有完成**。没有模拟截图，也没有假称用户人工点过 QGIS。QGIS 版本官方文档为 [空间连接](https://docs.qgis.org/3.40/en/docs/user_manual/processing_algs/qgis/vectorgeneral.html#join-attributes-by-location)、[交集](https://docs.qgis.org/3.40/en/docs/user_manual/processing_algs/qgis/vectoroverlay.html#intersection)（对应实测版本，并非称其为最新版本）。

## 2. 实际计算三方逐行对照

| 观测 | Copilot | 独立 Python | QGIS |
|---|---:|---:|---:|
| 0 m 唯一内部 / 无候选 | 47 / 55 | 47 / 55 | 47 / 55 |
| 0 m 候选边 | 47 | 47 | 47 |
| 25 m 唯一内部 / 仅近邻 / 无候选 | 47 / 14 / 41 | 47 / 14 / 41 | 47 / 14 / 41 |
| 25 m 全候选边 | 80 | 80 | 80 |
| 面积分配正面积关系边 | 7 | 7 | 7 |
| 源总量 | 8415 | 8415 | 8415 |
| 分配估计 | 5683.724014271155 | 5683.724014271155 | 5683.724014266438 |
| 未覆盖余量 | 2731.2759857288447 | 2731.2759857288447 | 2731.2759857335623 |
| 守恒误差 | 0 | 0 | 0 |

独立跨工具比较脚本 `evaluation/benchmark_compare.py` 不调用任何产品计算函数。Copilot 和独立 Python 在 3 轮全部 102 点的状态、39 面原始ID、0m及25m的关系键、类型和距离完全相同；逐源、目标和7边对面积/权重/分配估计逐字段比较，最大差 0。QGIS 三轮 CSV 完全一致，第一轮 QGIS 实际 GPKG 与 CSV 标准化后与另外两方逐边比较：102/39 ID、状态和关系均完全相同；25m 最大距离差 `2.1898e-9 m`、交集面积最大绝对差 `6.8672e-7 m²`（相对/绝对联合容差内）、源面积最大差 `1.5003e-6 m²`、权重最大差 `1.8254e-12`、分配边最大差 `1.2181e-8`，总估计差约 `4.717e-9`。均通过预设容差。不同 CRS/GEOS/PROJ 软件版本和投影运算路径可能产生微小数值差；本实验不能声称精度有超越。这是同一真实公共固定几何样本的技术一致性，不是身份或目标总量真值、亦不是对新城市泛化的精度实验。

## 3. 时间与操作证据（没有人工耗时）

| 路径 | 真正测量的量 | 三轮中位数（范围） |
|---|---|---:|
| 独立 Python | 两任务含 0/25m 与面积的合并纯计算，已输入 | 0.00961s（0.00950–0.01021） |
| 独立 Python | 两任务合并 worker 内部 I/O+计算+GIS 写出 | 0.24097s（0.23892–0.24693） |
| 独立 Python | 两任务合并 fresh process 启动至 GPKG/CSV/JSON/清单写出 | 0.68764s（0.68432–0.70281） |
| QGIS Processing | 预启动 QGIS 引擎，点任务含0/25m、GIS/CSV 写出与 QGZ 读回 | 0.15087s（0.13765–0.26627） |
| QGIS Processing | 预启动引擎，面积任务计算/GIS/CSV 写出与 QGZ 读回 | 0.12032s（0.11424–0.21108） |
| Copilot 浏览器 | 点任务0/25m，实际操作脚本、复核、下载、重新打开与重新交付 | 1.53349s（1.44474–2.41283） |
| Copilot 浏览器 | 面积任务，实际操作脚本、复核、下载、重新打开与重新交付 | 1.26213s（1.22078–1.45617） |

Copilot 每任务 24 个明确的语义动作（例如选择一个文件、复核一例、点击导出）；另有8/9个负例动作，单独记录点0.26663s（中位）/面积0.28316s。动作不是实际点击次数或人工操作步骤；脚本程序化上传比人工选择文件快，测时排除了浏览器启动、截图和独立校验。独立 Python 的脚本编写、试错、专业判断与学习时间未纳入；QGIS 脚本的准备时间、GUI 人工耗时和引擎首次启动也未纳入。云端 QGIS 与 Windows Python/浏览器非同一硬件，且包装输出/重新打开范围不同。因此**时间不能直接排名、不能换算节省多少人工时间或宣称 Copilot 更快**。本次是三轮技术重复，非真实操作者研究，也没有统计显著性或销售结论。参见 `evaluation/workflow_benchmark_summary.json` 的聚合阶段数据及实测条件。

## 4. 真正的差异在哪里

| 指标 | Copilot 实际观察 | 独立 Python / QGIS 实际观察 |
|---|---|---|
| 空间底层计算 | 与成熟工具完全一致 | 已证明可做；Python 脚本和 QGIS 都可改写规则、输出相同边，无算法独占。 |
| 对人工而言的审核工作流 | 一处明确检查语义、按状态筛选，地图连到原候选证据、固定备注，交付含明确限制。真实浏览器两模式均保存、关闭页面、重新绑定原输入、重新计算、恢复备注/选中状态；导出的 JSON/CSV 字节一致，GPKG 业务表逐行一致（容器时间戳可能不同）。 | 独立脚本本次特意实现了固定备注、原始字节SHA清单、重复执行和错源拒绝；QGIS 引擎实际写 GPKG/QGZ 并恢复通用测试备注。QGIS 模型、项目或编程工具也能实现相同防护，但本次 QGIS 原生脚本没有完整自动错源门禁、25m GPKG 或 Copilot 所有复核状态。不能声称 QGIS 不具备这些能力。 |
| 结果过期风险 | 6/6 刻意错误源重绑定被实际拒绝；改变半径/字段再改回仍不会静默恢复可导出的旧结果；重新计算后才能交付。 | Python 清单对原字节变化拒绝，且这次严格到空格变化，比规范化内容绑定更严格；QGIS 本次项目读取是结果/备注恢复，不是已验证的重新绑定错源拒绝流程。 |
| 通用性 | 四个窄任务、局部数据、静态和离线，特定格式与几何限制，尚无大规模/本地正式人工效率验证。 | QGIS 提供广泛的编辑、格式、分析、样式、插件与模型；Python 更灵活、可重用程序和批处理。不能用小数据两任务证明其整体替代。 |

**实际产品价值假设**：给常做跨源数据匹配、统计变量空间转换的研究者/初级GIS分析师一套少踩坑的复核、判断和证据交付流程：状态透明、来源有据、错误源阻断、可恢复，而不是告诉客户原技术不能做。Copilot 不需要在这个流程中调用 AI，因此其当前价值主要来自领域规则和工程设计，未验证用户是否愿为之付费。来自同一几何引擎体系的结果一致正常，独立脚本也用相同标准库思想；不是独有算法。

## 5. 下一阶段决策

1. 暂不堆新空间算法。先做一次真实专业用户的小样本人机任务对照。同一机器同一份 QGIS 用户、Python 用户（非同一人角色亦需培训程度记录）与 Copilot 用户，随机交叉顺序，先统一最小训练与数据包；任务包含边界/多候选/空值与错源负例，记录人工主动时间、等待时间、完成率、错误交付、重新定位/恢复次数、解释能力和主观负担。每人独立重复任务，至少 3 名真实不同经验用户作探索性试验；禁止把现在的自动化秒数当人效。可先由用户或真实 GIS 操作者打开实际 QGIS GPKG 项目做可交付验收。
2. 如果人机试验显示复核和闭环能省下错误/重复操作，继续聚焦可验证的多源证据复核；给 LinkedIn/GitHub 准备 60–90 秒实际演示及公开数据可复现说明（先人工核验），不要称准确率领先。若专业用户不认为有价值，优先把产品作为研究/工程案例，而非扩大平台。
3. 科研方法扩展只在具备公开、合适的真实验证数据时推进：有据格网支持范围、辅助数据加权人口/能耗估计，独立验证与不确定性；不要让无数据的功能变成宣传点。后续 AI 仅做可拒绝/可核对解释，保留确定性程序和人工确认。

## 6. 复现文件

- `evaluation/benchmark_python.py`：独立脚本，使用已安装的 Shapely/pyproj/pyogrio/GDAL 环境；按 `--help` 运行固定样本（附本协议 SHA）。
- `evaluation/benchmark_copilot_browser.py`：Playwright + Chromium，使用产品原基线；`--help` 可见参数，生成三轮点和面积截图/操作日志/下载输出。
- `evaluation/benchmark_qgis.py`：在 Linux QGIS 安装环境，以 `QT_QPA_PLATFORM=offscreen /usr/bin/python3 evaluation/benchmark_qgis.py <four-public-files-directory> <output>` 运行；三个重复皆真实处理引擎。`evaluation/benchmark_standardize_qgis.py <output>` 将实际 GPKG/CSV 标准化为对照JSON。
- `evaluation/benchmark_compare.py <python-output> <copilot-output> <comparison-json> --qgis <standardized-json>` 做独立逐行对照。`evaluation/workflow_benchmark_summary.json` 是仅聚合统计和版本/范围/来源SHA的公开安全记录；不要公开未经审核的实际 GIS 数据、包、复核内容或本机路径。

数据获得与许可见之前 `POINT_REVIEW.md` / `AREA_ALLOCATION.md`，样本 SHA 见协议。原始公共几何、GPKG、截图和完整临时日志均未提交 GitHub；实际截图仅私下提供。原D盘服务不改变。没有使用新的生产算法。