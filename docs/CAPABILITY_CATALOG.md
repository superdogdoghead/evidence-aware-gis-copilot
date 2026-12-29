# Analysis capability catalog

**Independent candidate, not a release.** Parent 325662ec0f2956daa107586b2eebeb527781a65e.

## Scope

A new local, bilingual task homepage `/home` (alias `/catalog`) lists seven implemented workspaces and two guided workflows. It highlights the research question, data format, actual methods and outputs, rather than describing every algorithm as an AI feature. Filters: all, data quality, attribute association and spatial estimation. All seven cards are visible by default. The point-guided and connected grid-allocation paths are prominent; the expert paths remain available. Existing polygon `/generic` welcome also links to the catalog. All seven workspace headers open the catalog in a new tab; this does not destroy the currently open page. Reopening another instance of the same workspace can still affect one-active-session generic state, so save first. The legacy building `/` is unchanged except for a catalog link.

## Method boundaries

- Polygon, point and attribute review expose candidate evidence, not ground truth or entity identity.
- Grid reconstruction uses authoritative square-grid geometry definitions; it does not interpolate values or turn arbitrary observations into statistical cells.
- Area/auxiliary interpolation gives defensible model contributions under assumptions; differences do not establish measured error or improvement. Uncovered contributions are not evidence of zero total.
- Zonal statistics requires admitted local north-up projected-metre GeoTIFF and declared numerical semantics; no external tiles or provider calls. NoData and missing/outside coverage are not measured zero.
- Input formats, bounds and delivery vary by module; exact instructions remain on each workspace. The output lists only implemented formats (three native GeoPackage paths; the other modules deliver GeoJSON/CSV/JSON or support/evidence files).

The UI navigation releases no data and performs no local analysis until the user selects an actual workspace. The existing algorithms and input contracts are unchanged. The area workspace now explicitly labels zero coverage/zero contribution as absent source support rather than an observed zero, and raster results carry an upfront shared-centre/overlapping-zone non-additivity warning. These are explanation fixes, not a change to exported data or an overlap detector.

## Independent user scenarios and next steps

See the separate applied and research review from the current product evaluation. Prioritize (1) consistent uncovered-target semantics between expert and guided allocation (contribution can be zero, but unsupported estimate must be null; do not silently relabel zero), (2) make analysis CRS and denominator / assumptions transparent and stable, then (3) method sensitivity plus independent validation across real workflows. Avoid promoting model-difference metrics as empirical accuracy.

## Verification

Run the existing full unit suite and actual browser checks:
```sh
python -B -m unittest discover -s tests -v
python -B evaluation/catalog_browser.py <output-dir> --chromium <chromium-executable>
python -B evaluation/grid_allocation_workflow_browser.py <output-dir> --chromium <chromium-executable>
```
The browser check verifies all tool destinations, bilingual persistent language, filter counts, desktop/mobile bounds, catalog return without replacing the active work tab, no external traffic, and no JS errors. The test does not measure human completion time. Existing computation acceptance is separately covered by the original workflow suite. No private source data is committed.

### Results (Windows)

- Full unchanged unit suite **153/153 passed**.
- Actual Chrome: all seven mode destinations, both guided paths and point expert; catalog return opens a new tab; previously accepted polygon controls remain visible. English and Chinese persisted after reload; all filter counts correct (3 QA, 3 association, 4 estimation, 7 total); 1600 px and 390 px both languages had no document horizontal overflow; zero external requests or JS errors.
- Existing connected grid browser suite: equal synthetic totals (45 allocated, 105 residual; auxiliary 100 vs uniform 50); exact saved evidence reopen, no source support reupload or stage navigation, invalid incomplete coverage blocked, no external traffic/JS errors. [Structured summary](../evaluation/capability_catalog_summary.json).
- Local HTTP health verified both new home and unchanged older services at acceptance time. No production release or main merge.
