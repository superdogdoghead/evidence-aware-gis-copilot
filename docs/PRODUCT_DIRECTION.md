# Product direction / 产品开发准则

**Purpose / 核心定位：面向不一致空间数据的证据化复核与交付流程。** An open-source, local-first evidence review and delivery workspace for inconsistent geospatial data. Lower the barrier to checking results, preserve human decisions, and make the result reproducible across research and operational GIS projects.

Not a replacement for QGIS, not a general-purpose GIS chatbot, not a new GIS engine, and not a Germany-only building heat-demand tool. Reuse trusted GIS methods and integrations instead of competing on algorithm count. Do not equate spatial candidates with verified identity, conservation with accuracy, same-source comparison with independent validation, or a simulated case with real observations. No unattended source correction or private-data upload.

## Development order / 开发顺序

| Priority | Workflow and user need | Current evidence and next gate |
| --- | --- | --- |
| Now | P12 release safety, then human acceptance | Independent polygon tabs and exact-source draft recovery, modern root entry, data-free teaching case and real-case preparation are implemented and technically tested. Review the actual candidate, not just screenshots. |
| P0 | **Import-time data health check / 数据健康检查**: show CRS, required/missing fields, duplicate IDs, invalid geometry, coverage gaps and incompatible units before running. Explain risk and suggest next steps; never silently repair. | Existing CRS, geometry validity, field profiles and preflight checks are partial foundations. Consolidate only missing checks and friction; verify malformed data, ambiguous units and same-name replacements. |
| P0 | **Cross-source differences / 跨源差异复核**: prioritize possible omissions, overlap, displacement, 1:N correspondences and attribute conflicts. Locate anomalies on map, compare evidence side by side, record human decision. | Polygon/point candidates, map-list linking, preflight, threshold sensitivity and review notes already exist. Improve risk triage, clarity and actual review completion, not the number of matching algorithms. |
| P1 | **QGIS handoff / 无缝 GIS 交接**: open useful GeoPackage layers, meaningful styles and a portable project in QGIS; keep source IDs and decision lineage. | GeoPackage/CSV/JSON/Markdown and source-bound projects already exist. Test layers, relationships and geometry against real QGIS; project/style packaging is planned, not complete. |
| P1 | **Batch review and update / 批量复核与更新对比**: repeat a bounded workflow over regions or versions and highlight only new/changed anomalies. | Saved projects and exact-source experiment replay exist; cross-version diff and scoped batch processing are planned. Never carry old decisions to changed evidence without an explicit valid mapping. |
| P1 | **Reproducible research / 科研复现实验**: preserve original input versions/hashes, parameters, methods, common-sample differences/error, uncertainty interpretation, human judgments and an auditable evidence bundle. | Existing grid research chain, scenario/interval diagnostics, frozen public case and evidence bundles demonstrate elements of this. Generalize beyond German schemas; inspect source permission, coverage, independence and reproducibility first. Do not reimplement entire dissertation models merely for a demo. |
| P2 optional | **Agent Skill / local API thin adapter**: expose stable bounded operations for an external agent only if users need it. | Do not refactor or add a new chat interface just to support agent tooling. Data stays local; explicit confirmation, schema validation and human review remain mandatory. An external promotional invitation is not proof of user need. |

## Development gate / 每次迭代必须回答

1. **Real need**: Who performs this task, which decisions are hard, what can be wrong, what is the current workflow and handoff? Use an actual representative dataset and a specific recurring task.
2. **Alternatives**: What do QGIS/ArcGIS, FME, GeoPandas/PostGIS and code agents already do? What is already implemented in this repo? Prefer integration and removing steps; refuse duplicates without an evidenced workflow improvement.
3. **Proposed change**: State smallest coherent scope, inputs/outputs, intended evidence, limitations, and explicit refusal conditions (missing/changed sources, ambiguous geometry/units, invalid rules, inadequate validation). Do not advertise planned capabilities as shipped.
4. **Verification**: Independently compare computations with reference QGIS/Python or appropriate source evidence; test normal, edge and adverse paths through the actual UI. Confirm source/provenance binding, privacy, exports, bilingual/mobile clarity and regression. Record exact candidate commit and what could not be verified.
5. **User validation**: Recruit 5–10 practicing GIS users/researchers for comparable tasks against their current QGIS or Codex workflow. Measure total completion and handoff time, errors/omitted review cases, rework, and deliverable quality (including re-opening by another person). Randomize/order tasks where practical; distinguish automated click counts from actual human time. Require repeated use or a willingness-to-pay test before claiming business value, and never infer commercial demand from vendor surveys or technical PASS alone.

## Evidence and competition / 证据和竞争基线 (reviewed 2026-12-30)

- [QGIS Documentation User Survey 2024](https://qgis.org/community/foundation/annual-project-reports/QGISDocumentationUserSurvey2024.pdf): 1,510 respondents. A useful signal of skill and documentation needs, not a representative estimate of all GIS users.
- [CARTO State of Spatial Analytics 2026 summary](https://www.carto.com/blog/spatial-analytics-in-2026-whats-changing/): survey of over 200 practitioners; nearly 30% reported data access/integration delays as their primary obstacle. Vendor survey, subject to selection bias; not demand for this specific product.
- [ArcGIS Data Reviewer](https://pro.arcgis.com/en/pro-app/3.6/help/data/validating-data/get-started-with-data-reviewer.htm): mature automated and guided quality review. Compete on accessible, local, auditable cross-source workflow only if independently shown to help.
- [FME ChangeDetector](https://docs.safe.com/fme/html/FME-Form-Documentation/FME-Transformers/Transformers/changedetector.htm): mature feature-level additions/deletions/changes; version comparison is not novel by itself.
- [QGIS Agent plugin listing](https://plugins.qgis.org/plugins/qgis_agent/): natural-language control of QGIS, optional local MCP and workflow replay. This is a plugin's listing, not a core QGIS capability guarantee. Generic chat and agent-control differentiation is weak; focus on evidence semantics and accountable decisions.

**Product claim:** the candidate is a technically validated, bounded workflow. Human efficiency, error reduction, retention and willingness to pay are open hypotheses. Keep this direction stable unless user evidence justifies a documented change.
