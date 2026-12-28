# GIS Copilot 中文人工验收候选

状态：**待负责人及专业 GIS 用户人工验收**。基于已经独立验证的 Owner Review 候选 `a30df9a4a15a8e1a42789eb2a99276cb85ed4d25`，仅增加 `/generic` 语言选项。不合并 main，不创建发布版，不覆盖用户的 G6.1 本地工作树。

## Windows 安全启动

建议在一个新的父目录执行，使用全新目录而不是覆盖或切换已有工作树（保留未提交工作）：

```powershell
git clone --single-branch --branch feat/gc-inspector-owner-review-zh-1 https://github.com/superdogdoghead/evidence-aware-gis-copilot.git gis-copilot-zh-review
cd gis-copilot-zh-review
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-generic.txt
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1
```

如端口 8783 已被已有会话占用，应先结束自己的旧 GIS 测试服务，或按 launcher 的 `-Port` 参数另选端口；不要结束其他人的任务。以终端显示的实际 localhost 地址为准，打开 `http://127.0.0.1:8783/generic`。右上「Language」下拉选择「简体中文」。语言切换即时生效，不刷新页面，偏好仅保留在浏览器本地；英文依然是新浏览器默认语言。服务以零预算本地模式启动，无需外部 AI API。

## 10–15 分钟人工验收

1. 「导入」→ 打开两个 GeoJSON/GPKG 多边形数据源，确认 CRS。也可在初始页使用「探索森林示例」，它是明确标注的合成数据，不能当作真实世界验证。
2. 「检查空间对应关系」→ 检查空间复核地图、统计卡与「聚焦地图」。筛选无候选、复杂关系或弱重叠，选中一条，点「缩放至案例」。无候选不证明数据缺失；重叠不证明是同一实体。
3. 检查选中案例的面积、IoU（仅独立一对一），填写「待进一步调查」与自己的备注。切换英文再切回中文，确认备注、筛选、案例和已计算结果仍在。
4. 「交付」→ 保存项目、选择导出范围、下载 GPKG/CSV 或 Markdown。共享前检查敏感字段和备注。重新打开 JSON 后再导入同一原始图层并重新绑定，确认复核恢复。
5. 依需要绘制或导入 AOI；重新计算后应清楚表明旧快照已历史化。尝试字段建议，仍只能加入待确认草稿，0 项可比显示“不适用”，不允许伪造语义可比声明。
6. 报告使用上不明白、难找到或明显错误之处。本次语言功能不能替代专业 GIS 人工验收。真实 NYC/OSM 案例及原验收说明见 [OWNER_REVIEW_WORKFLOW.md](OWNER_REVIEW_WORKFLOW.md)。

## 边界

- 仅 `/generic`（通用空间研究）的操作界面。旧建筑研究入口 `/` 和 release 工作台仍为英文，中文导航已显式标注「建筑研究（英文）」。
- 语言切换只修改 UI 文本节点与可访问性标签，不重新构建输入，不调用工作区 API，不修改下拉值、字段名、来源名称、类别值、CRS、单位、用户输入、内部枚举、快照或计算。原始 JSON、Markdown 报告、GIS 导出字段、默认持久化目标/映射依据不译，以保持证据可重现。原始诊断代码、无法匹配的后端诊断保留原文；未知报错增加中文「原始诊断」提示。原生文件选择器按钮/系统对话框跟随浏览器或操作系统语言。
- 语言偏好使用浏览器 `localStorage`，存储被禁用时仍可在当前页切换。未保存对话框为模态，先选择处理方式，再切换语言。

## 独立自动化验证

运行原英文 64/64 单测及 `verify_baseline.py focused`，G3 四域、G4.1、G4.2、G5.1、G5.2 离线浏览器回归，全部通过。新增实际 `/generic` 中文浏览器验收使用可复现合成几何（不是 GIS 用户真人验收，也不重复宣称北京或 NYC 实验）：

```powershell
$env:PROJ_NETWORK='OFF'
.\.venv\Scripts\python.exe -B evaluation\zh_review_browser.py local-zh-evidence
```

可设置 `GIS_BROWSER_EXECUTABLE` 为已安装 Chromium 路径。脚本从英文默认开始，中文导入并触发中文错误，复核并中英往返，验证案例 ID、复核备注、快照与配置未变，中文未保存对话框取消后仍保留备注；中文/英文项目 JSON 相同，Markdown 与 CSV 字节一致，GeoPackage 四张业务表（主/对比要素、候选对、导出摘要）内容一致；刷新后偏好保留，重绑恢复同一快照和复核；无效 AOI 中文诊断、有效 AOI、候选字段及 0 项可比预检均通过；窄屏没有页面横向溢出。0 外部 AI API 请求。验证中故意使用名为 `Primary` 的字段及 `Comparison` 类别，确认原始名称未被语言字典替换。
