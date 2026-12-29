# Observation validation of current additive allocation

Independent candidate (parent c310e9f4b599eae5057da6ac8989c10535b9f10b), not a release. The evidence-aware GIS Copilot remains seven workspaces, with a new validation stage inside current area and grid-allocation work.

## Workflow
1. Run area allocation or the existing grid-to-allocation workflow. Open **Validate against observations** in the result panel. No export/re-upload of the estimate or source support is required.
2. Select the original feature ID or explicit stable target property. Load a UTF-8 CSV with an ID column and a nonnegative numeric observed total. CSV IDs are exact strings; target integer IDs are converted explicitly, without stripping leading zeros. Each target and observation ID must be unique. Blank observed values are missing, not zero; unmatched IDs and exclusions are exported.
3. Declare matching units, time/period, observation source and compatible target meaning. Units/dates are exact explicit declarations; no conversion, inferred dates or external authenticity check. Grid estimate unit is fixed by the checked allocation. Select independent, same-source/internal or unknown relationship; independent source remains the user's declaration. Default minimum coverage is 100%, using the engine's declared numerical conservation tolerance for fully covered targets. Explicitly lower it if methodologically justified; nearly-full gaps due to straight-segment projection can fail a strict full threshold. Excluded and partial-coverage observations are not silently treated as full-zone results.
4. Calculate MAE, RMSE, signed mean bias (estimate minus observation), mean/max absolute relative error (positive denominators only; zero observations still enter absolute metrics). Counts preserve scored, missing, unmatched, below-threshold and no-support cases. Zero support sets validation estimate to null; expert engine contribution/export semantics are unchanged. Score nothing if no valid pair.
5. The main map switches to an error map (red high, blue low, grey excluded; WGS84 preview), with metrics, ranked cases, clickable polygons/rows and ability to return to the original allocation map. Export evidence JSON, CSV and GeoJSON. To reopen, recreate current original allocation, select original CSV and saved evidence, restore settings, reconfirm, then recompute. Any changed source, model settings, observation or validation configuration invalidates the displayed result and exports. The server independently re-runs original area/grid computation and checks the audit/workflow SHA on every validation. The sealed validation records allocation/downstream hashes, full canonical allocation payload hash, original UTF-8 observation bytes hash, method, coverage, values, statuses and geometry. For expert area input, the existing fingerprint is canonical parsed JSON, not the original file byte hash. No estimate fitting, ground-truth authentication or cryptographic signature.

## Scope / limitations
- Local CSV <= 4 MiB, 10,000 rows/targets; loopback request ceiling 32 MiB (includes source payload and reopening evidence). Keep original files; export may contain sensitive observed values, review before sharing. Empty/malformed/duplicate IDs, nonfinite or negative values, incompatible units or time, invalid saved fingerprint blocked.
- Only current uniform expert area and connected grid workflow (uniform or auxiliary available model), not standalone auxiliary/raster validation yet. An explicit grid workflow can assess either model separately; cross-model simultaneous sensitivity/holdout comparison is a next step.
- Output is descriptive sample error, not independent generalization, uncertainty intervals, confidence or formal accuracy certification. Full coverage and numerical conservation are not empirical accuracy.
- Area expert no-support output still uses its existing contribution 0; new validation outputs NULL estimate and status no_source_support. A dedicated expert export contract migration is next, not a hidden change to old results.

## Real public sample
U.S. Census Bureau 2020 TIGERweb Kings County, NY: seven full tracts, four voting districts. No geometry clipping. Target official POP100 stripped from target GeoJSON before prediction and held as CSV for the subsequent validator. Same year and same-source counts aggregated to different supports; **internal check only**, not an independent field survey or separate locality. See `evaluation/acquire_validation_sample.py` for exact layer endpoints, bbox selection, stable GEOID and POP100. All raw geometry stays in local runtime output; no private data committed.

Windows actual browser from homepage: source total 15,330; allocated 5,773.609556; residual 9,556.390444, conservation error 0. Four full source-supported voting districts scored. Independent brute-force pyproj/Shapely source intersection / source area predicts the same estimates and errors:

| GEOID | Held-out POP100 | Estimate |
|---|---:|---:|
|36047000903|2437|2448.348249|
|36047000920|1352|982.606352|
|36047000921|1558|1431.907876|
|36047000923|1105|910.747080|

MAE 175.271735 people; RMSE 218.067576; bias -169.597611; mean absolute relative error 13.365084%; max absolute relative error 27.322015%. This illustrates why conserved allocation cannot establish measured accuracy. The four targets are not an inferentially representative test.

## Verification
```sh
python -B -m unittest discover -s tests -v
python -B evaluation/acquire_validation_sample.py <public-data-dir>
python -B evaluation/observation_validation_browser.py <out-dir> <public-data-dir> --chromium <local-chrome>
python -B evaluation/grid_allocation_workflow_browser.py <out-dir> --chromium <local-chrome>
```

- 9 new focused tests cover scoring/zero denominators, missing/no support, exact feature and property IDs, duplicates, malformed CSV, dates/units, explicit coverage thresholds, grid uniform and auxiliary selection, changed source fingerprint, tampered/sealed evidence and reopen.
- Windows full suite 162/162 passed. Actual Chrome public Census import, independent arithmetic, all four results, CSV/GeoJSON/JSON read-back, byte-identical saved validation reopen, unit mismatch block, settings/upstream changes lock, direct grid validation without reupload, English/Chinese and 390px mobile with no document overflow, no external browser traffic/JS exceptions. Existing grid workflow regression passed. [Structured results](../evaluation/observation_validation_summary.json).
