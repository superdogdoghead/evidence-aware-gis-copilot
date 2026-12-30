# P3 — Linked controlled research workflow

## Need and scope

The real public Kiel audit showed 79 UI actions for two controlled weight experiments, a three-scenario comparison and a deterministic range diagnosis. The existing engines already handled these calculations correctly. The friction was extracting two P0 ZIP files, matching IDs and estimates, making three intermediate CSVs, uploading them again, and redeclaring the already checked quantity/support. The scenario tool only saw 66 published IDs, so the 34 unpublished slots survived only as user-entered context rather than structured evidence. The new path eliminates this gap; it does not invent a GIS algorithm or reproduce the thesis heat model.

## One workspace

From Home → guided cross-scale research, reconstruct the original fine/coarse data and run weight A using the existing source, unit, date and weight confirmations. In the results panel, click **Keep current as Weight A**. Change the weight GeoTIFF and its metadata, confirm and run weight B. Select **Also show deterministic sensitivity ranges** only if wanted and click **Compare both retained experiments**. Download one linked research ZIP. The plain P0 bundle and separate manual scenario/interval pages remain available.

Both original controlled experiments are recomputed by the server, not trusted as client-supplied result tables. Each must match its expected result fingerprint. Exact original fine/coarse bytes, clipping receipts, mappings, native CRS, lattice and scope, indicator, unit, period, reference, derived geometry/observation fingerprints, pair sample, per-slot membership, published values and uniform baseline must match. Only distinct weight data/band/semantics can be linked; a mere metadata rename is not a new method. The interface disables comparison for mismatched source declarations and invalidates outputs on input or range-choice changes. Retained A is in memory only, not silently persisted, and clears when the reconstructed fine result changes. A and B use distinct weight source metadata confirmed separately.

Use the actual lattice key (column/row) as the linked stable slot ID, including an unpublished cell without an original source ID. The original source stable ID, geographic bounds, publication state and observed value remain in a separate mapping. Unpublished / reported-missing slots have null estimates and observations, not zero. Reuse existing scenario engine on full expected roster and same numeric common subset; explicit same-source reference and original relative-error denominator. Optional range = min/max of Uniform and a weighted point estimate for each cell. It is deterministic disagreement only, not a probability, prediction interval, confidence interval or quantile. The existing interval engine receives no observation reference, nominal level or score.

The ZIP contains both independently sealed P0 parent packages, a sealed chain.json, scenario evidence and row CSV, internally derived reusable scenario/reference CSVs, optional range evidence/row CSV/derived range CSV, manifest of every artifact SHA-256/size, and instructions. Raw original source files are not included. Parent P0 packages themselves include derived geometry/observations; review before sharing. All hashes prove integrity and recomputation, not external authenticity/independence. Current implementation accepts two original runs, not arbitrary archive import or a general experiment DAG; max 2,000 declared slots and existing P0 bound of 500 published targets, existing local request/response size bounds, plus 64 MiB combined uncompressed archive cap. Large dual inputs may exceed the existing 32 MiB request limit; subset/smaller input required. No partial cross-method fitting, no implicit probability. Restore: extract chain.json, reconstruct and retain A, run B with exact original files and settings, select same sensitivity choice, load chain.json and Verify. Two parent packages can also be reopened separately through P0.

## Real public research acceptance

Same Kiel observation area as the independent audit: EPSG:3035 East [4329000,4330000), North [3468000,3469000), 1km, 100 original 100m slots; actual 1950–1959 construction-period building counts from [Destatis national ZIP](https://www.destatis.de/static/DE/zensus/gitterdaten/Gebaeude_nach_Baujahr_Jahrzehnte.zip) and two native TIFF proxy weights derived from a fixed public [OSM Kiel map snapshot](https://api.openstreetmap.org/api/0.6/map?bbox=10.12,54.317,10.14,54.329), © OpenStreetMap contributors ODbL. Current OSM closed building-way snapshots (553 explicitly residential, 1040 all buildings) are neither complete nor contemporaneous with 2022 census. No private thesis input or unpublished manuscripts. 66 numeric slots, 34 unpublished, 27 zero and 39 positive. Fine sum151, official coarse165, difference−14. Official coarse only reconciles; fine-published total is the controlled source, so no independent observation validation or prediction of missing cells.

Prior QGIS 3.40.6 raster-provider + arithmetic independent reference used the same aligned TIFF at 100m cell centers. All 198 actual estimates match within 1e−8 and both parents' original scientific result SHAs unchanged: 807953a9730661d4124b625f822caaaa00359040e185f2a742b1f4774abe7687 and 58e9c5bc67cc64b78d58416ae2b39fd5bab935d7e1bd31377d0d1d8c42aa6730. The full scenario roster is now 100 with 66 complete/scored; 34 remain null. All sums151. MAE 1.871901/1.881014/1.954371, RMSE 2.274797/2.316555/2.420552, MARE 34.6295%/44.3208%/39.8008% (uniform/residential/all-building). In this limited same-source case, neither proxy improves these errors. No universal method ranking. Optional two deterministic mean widths1.138683/.603503; no coverage/score.

### Measured scripted actions

Identical counting method to prior case: selector operations including workspace card, language selection, input mapping/declarations, file selections, clicks, checkboxes and downloads. Excludes real-human time, external data preparation, waiting, re-open and negative tests; not a measured productivity claim.

| Main task | Previous | Linked |
|---|---:|---:|
| Actual UI actions | 79 | 39 |
| Original input selections | 3 | 3 |
| Intermediate selections | 3 | 0 |
| Transitions between research workspaces | 2 | 0 |
| Downloads | 6 | 1 |

Fresh browser bound the original ZIP and both TIFFs, re-ran both original computations, selected saved chain.json and verified; entire linked ZIP byte-identical on this tested runtime. Manifest hashes and nested original parents verified. Tampered chain or changed sensitivity choice rejected; changing statistical unit while retaining A disables link and clears linked export. Explicitly deselected ranges result in an archive without interval outputs. Negative synthetic tests include mismatched indicator/source/unit/time/scale, missing coarse source, metadata-only rename, duplicate parents, stale parent bindings, edited/resealed evidence. Zero page errors/external requests. Desktop1600 and mobile390 Chinese no horizontal page overflow. New chain SHA b5d98b7f6f71a293c7f2fb4bb9f1420d51b54126381eca17ff0909ca19a366cb.

All 223 unit tests (219 previous + 4 new) pass; focused frozen baseline pass, manual P0/P1/P2 browser regression pass. Source data and screenshots remain off-repository; no public main merge, release or marketing updates. Cloud verification; Windows deployment subject to actual device availability.

## Repeat

- `python -B -m unittest discover -s tests -q`
- `python -B evaluation/verify_baseline.py focused`
- `python -B evaluation/research_chain_browser.py OUT ORIGINAL_ZIP PUBLIC_KIEL_AUDIT_DIR CHROME`
- Existing `research_workflow_browser.py`, `scenario_comparison_browser.py` and `interval_diagnostics_browser.py` remain independently usable.

Kiel audit dir contains public-derived TIFFs, audit.json from the previous script, qgis-reference.json, and previous parent evidence. Original archived data SHA must match previous audit. See the separate public audit evidence package for preparation steps; OSM live data can change. Independent human usability trials and authorized external observational data remain unmet. Future development should address a demonstrated user need rather than add more overlapping GIS methods.
