# P6 – Interactive workspace UI

Candidate based on P5 (8e027a4bd9623d3bd2c771aa874807eac89d04c6). Presentation only; no numerical engine, algorithms, outputs or original source files changed.

## Design references
- [ArcGIS Pro Error Inspector](https://pro.arcgis.com/en/pro-app/3.6/help/data/validating-data/configure-the-error-inspector-pane.htm): filterable error queue and focused selected-record details.
- [QGIS Map View](https://docs.qgis.org/4.4/en/docs/user_manual/map_views/map_view.html) and [QGIS tools and panels](https://docs.qgis.org/3.44/en/docs/user_manual/introduction/general_tools.html): map as central workspace and optional panels.

The Copilot homepage pattern is extended with compact keyboard-accessible tool selection, localized file controls, result-first polygon/point views and expandable explanation cards. Only display design/layout is changed. Mandatory definitions and scientific caveats remain accessible; critical caveats stay visible. Numerical evidence and export encoding remain unchanged.

## Before/after actual browser check

Windows Chrome, same task and 1280 × 720 viewport, P5 vs P6, offline. Character counts measure visible text in the tested task viewport (not full source text); map area is visible pixel intersection. Scripted actions do not measure human efficiency.

| Task | Visible text characters before → after | Visible map px before → after | Scripted actions |
|---|---:|---:|---:|
| NYC polygon QA 39/58 | 1971 → 1359 | 96038 → 200311 | 8 |
| Threshold sensitivity | 1121 → 920 | 295547 → 304316 | 10 |
| NYC point review 102/39 | 1680 → 1042 | 97399 → 239260 | 4 |
| Representative synthetic research grid | 624 → 567 | 190918 → 198953 | 49 |

Mobile Chinese 390 × 844: polygon 341→323, threshold 417→417, point 412→369, grid 258→240. Polygon/threshold map areas unchanged; point map is above the results anchor in both; grid map area 36792→35469. No overflow or page errors. Threshold mobile unchanged and point map position remain potential future refinements.

The grid fixture is an intentionally synthetic 8-slot case, only three common scored cells. No independent validation or human speed claim. The actual NYC layers are public, not included in this branch.

`evaluation/interactive_workspace_browser.py` opens existing routes from the homepage, executes each task, captures matching viewports and verifies exact equality for polygon snapshot, threshold JSON, point JSON, grid ZIP and chain. Browser external calls 0. Unit tests 227/227; focused baseline PASS.

Previous P5 semantics preserved: 21 removed edges / 41 affected features, source binding, scoped ZIP with original source bytes excluded, raw exports unchanged.


Point review final refinement: responsive polygon evidence table with fixed minimum widths, single-line source ID, exact full source/key accessible by tooltip and selection, sticky headers/identifier column, localized labels and accessible numeric cell names. Chrome verified desktop 1280 and Chinese mobile 390; table scrolls within its own panel, not the page. Final screenshots start at the actual results panel top rather than the previous export-scroll position. P5 bundle SHA remains exact; G3 forest/land/building/energy browser regressions pass.
