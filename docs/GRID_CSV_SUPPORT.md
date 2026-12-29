# Documented CSV grid support and explicit unpublished cells

## Scope

The existing Grid support workspace now accepts scoped point CSVs (up to 5 MiB, 10,000 rows; the generated GeoJSON must also fit the existing 8 MiB reconstruction admission limit). The whole national table must be filtered first without modifying the selected records. This is not an arbitrary XY importer: choose encoding (UTF-8/BOM, Windows-1252 or Latin-1), delimiter, decimal separator, stable ID, easting, northing, numeric field, missing tokens and published-zero tokens. Confirm the projected metre CRS, lattice origin, size, point convention and metadata, not inferred from field names. Zensus 100m is an editable mapping preset only.

CSV bytes are encoded in a deterministic input envelope; the evidence seals exact CSV bytes separately (csv_bytes_sha256), the received envelope (source_raw_sha256), the canonical converted source and generated support. Other input attributes remain strings; the selected numeric field is numeric in the generated support. Original value tokens and statuses are recorded. No published or unreported value is silently imputed. Duplicate IDs/cells, off-lattice coordinates, undeclared value codes, inconsistent row widths and invalid coordinate ranges fail. Explicit user-declared zero codes can include privacy-perturbed zeros; do not infer an underlying true zero. Reported missing rows are validated geometrically before excluding. A blank rectangle means no inference about absent cells. Optional integer lattice indices [minCol,minRow,maxColExclusive,maxRowExclusive] declare a complete rectangle of at most 10,000 cells. Grey hatching shows unpublished cells and orange hatching shows reported missing. Neither enters exported numeric support nor downstream allocation. Outside the rectangle remains distinct. This is a declared study rectangle, not metadata authentication, so do not equate absence with a specific confidentiality mechanism.

The checked CSV result uses the existing grid-to-allocation chain. Reopen recomputes from original CSV bytes, settings and target; source/mapping change invalidates exports. Existing GeoJSON-only contracts are unchanged. Long IDs wrap with full titles. The paired observation panel displays a collapsible positive/zero strata summary calculated from already sealed per-target rows; it does not change the existing evidence schema/sha or add unobserved values. Relative statistics for zero observations are blank with relative n=0. Arbitrary coarse-zone strata and missing-area overlay on independent allocation/validation maps remain separate future work.

## Real Flensburg case

Official Destatis Zensus 2022 construction decade tables: https://www.destatis.de/static/DE/zensus/gitterdaten/Gebaeude_nach_Baujahr_Jahrzehnte.zip ; publication metadata https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/_publikationen.html ; confidentiality https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Methoden/geheimhaltung.html . ZIP SHA256 9f9f8f73f6ca68f6ff63846466f9fa0ece57dbb3e7d6af4c080aa44c98cc2283. Select original header and unchanged 100m lines with centres within EPSG:3035 E 4282000–4285000 / N 3519000–3520000 (exclusive upper bound); subset SHA256 c65ec00f66ac3b87accc31f0820eebddeb4d0a1f0e010bfcc88d3d785ffe73cd. Verified 141 published rows, 159 absent, 93 zero/published coded zero, 48 positive; 330 published total. The published coarse total 376 differs by 46; this does not isolate a cause and is not an independent ground truth. Actual CSV browser export contains 141 numeric features and no absent feature; evidence records all 300 declared slots. Browser compared the export to independently parsed source IDs and counts. Grid workflow uses these actual rows to test source total and exact evidence reopen (not a prediction experiment).

Previous public allocation case uses OSM explicit residential footprint proxy (current map, not complete 2022 residential stock; https://api.openstreetmap.org/api/0.6/map?bbox=9.392,54.773,9.443,54.787) and controlled published-cell support only. Actual two method comparison remains identical: MAE uniform 2.560959, weighted 2.387288, RMSE 3.544756/3.374078, MARE 48.0564%/54.0898%. New strata derived and independently reproduced from sealed rows:

| Published count | N | model | MAE | RMSE | relative N | MARE |
|---|---:|---|---:|---:|---:|---:|
| zero | 93 | uniform | 1.883385 | 2.303636 | 0 | n/a |
| zero | 93 | weighted | 1.614070 | 2.278407 | 0 | n/a |
| positive | 48 | uniform | 3.873760 | 5.160305 | 48 | 48.0564% |
| positive | 48 | weighted | 3.885398 | 4.835685 | 48 | 54.0898% |

Overall improvement came mainly from lower errors at published zero cells; positive-cell MAE slightly worsened. Model weights are not calibrated by target observations, but observations are same-source internal checks. No independent accuracy or heat demand claim.

## Reproduce

- python -B -m unittest discover -s tests -q
- python -B evaluation/verify_baseline.py focused
- python -B evaluation/grid_csv_browser.py OUTPUT DEST_STAT_ZIP CHROME
- python -B evaluation/flensburg_strata_browser.py . EXISTING_PUBLIC_CASE_DIR OUTPUT --chromium CHROME

The last script needs the previous public case packet generated by its documented reproducible preparation (official ZIP and public OSM source, not shipped here). No raw public data or runtime artifacts are added to this branch.

## 中文

格网 CSV 可直接导入：明确编码、分隔符、小数点、稳定 ID、XY、数值字段及缺失/发布零标记。只有用户明确声明完整格网范围后才显示未发布单元；不估值、不作为零计入分配。原 CSV、转换配置、支撑面均有指纹。真实 Flensburg 三个 1km 格网中 141 个有发布数值、159 个缺行，发布细格合计 330（粗格公布合计 376）。同源校核的零值组和正值组分层揭示总体 MAE 改善主要来自发布零值组，正值组 MAE 略升。零值不进入相对误差。粗格分层及独立误差地图缺格叠加仍未实现。