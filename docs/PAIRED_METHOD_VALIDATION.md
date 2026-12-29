# Paired method validation on identical targets

Independent candidate based on f974238d9b59f2a5b48141c9eb126a9394515993. No new standalone workspace and no estimator changes. The existing **Auxiliary-weighted interpolation** workspace and auxiliary branch of **Grid → allocation** now expose a shared "Both methods on identical sample" option in the observation validation panel. The old uniform-only expert area mode and original single model validation remain unchanged.

## Functional contract
- The server reconstructs the original auxiliary comparison, verifies the existing combined allocation/workflow SHA exactly and uses **one underlying result** containing both models, the same source, target and explicit analysis CRS. The paired evidence records uniform baseline hash, combined auxiliary comparison hash, source/target/aux raw and canonical hashes, configuration, selected target ID, unit/date, coverage threshold, raw observation CSV hash, and hash of the explicit common scored target list. A changed input or settings locks exports and requires recomputation.
- Target IDs are unique stable feature IDs or explicitly selected properties; observation strings remain exact. Unit/date declarations must match. Observations must be nonnegative and finite. Duplicate IDs, conflicts and invalid source evidence block. Unmatched observations, missing observations, no support, low coverage and missing model estimate are reported, not silently zeroed.
- Metrics use the exact same ordered common observed targets with both available estimates and eligible source coverage. A target valid for only one model is excluded from *both* model metrics, even though its individual availability is reported. Zero observations remain in MAE, RMSE and bias but excluded from both relative error denominators. Each model reports available, coverage eligible, individually eligible, individually excluded, eligible but not paired, status reasons and paired-scored counts. The full source balance and remainder are reported per model separately from the sample metrics. Numeric estimates with no support are NULL in validation, not measured zero.
- Without observations, explicitly choose numeric-only; no error or accuracy metrics are computed (null), observed count zero, no fake measured values. Differences and full-source balances remain; no external uncertainty or improvement claim.
- The main map switches among difference (auxiliary minus uniform), ordinary signed error and weighted signed error; the two error modes share the same diverging color scale. The dock displays both metrics, comparison sample size and selected target with both estimates, observations and errors. Difference may display numerically comparable supported targets lacking observations; error modes score only common observed sample. All sources, targets, weights and observations remain local. Evidence JSON, CSV and GeoJSON export contain common-sample hashes and both estimates/metrics. Reopening requires original estimate inputs and observation values (if provided) and matching evidence; recomputation must equal saved SHA. The hash is a reproducibility check, not an authentication signature.

## Public real geometry sensitivity benchmark
Seven full US Census Bureau 2020 tracts and four voting districts in Kings County, NY, from the previous observation sample (`evaluation/acquire_validation_sample.py`): source population total 15,330; target POP100 removed from the target prediction file and later provided as CSV. Use `evaluation/acquire_count_grid.py` to acquire public NYC Office of Technology and Innovation Building Footprints record intersection counts from the official ArcGIS service. Six non-overlapping rectangular cells fully cover source extent plus 0.001° margin; query returnCountOnly intersects each envelope. Counts [0,20,365,0,137,2851] were retrieved 2026-12-29 UTC. Adjacent crossing records may repeat; the rectangles have equal angular, not exact equal metric area. No point/feature assignments or 2020 building vintage are inferred. Assign the stipulated index 1+count (including 1 for count 0) as constant nonnegative relative density in each cell. Thus full **geometrical** classification is checked rather than asserting complete historic building inventory or setting unclassified regions to zero. This model is deliberately hypothetical, independent of the target POP100, not fitted or calibrated, and has a significant data-vintage/support mismatch. The same-source population aggregates are internal validation only.

Actual browser, with independent brute-force pyproj/Shapely source/target/auxiliary triple intersections in the shared recorded LAEA:

| Metric (4/4 identical targets) | Uniform | Auxiliary 1+count |
|---|---:|---:|
| Allocated | 5773.609556 | 6411.291722 |
| Source residual | 9556.390444 | 8918.708278 |
| Conservation error | 0 | 0 |
| MAE (people) | 175.271735 | 288.639595 |
| RMSE (people) | 218.067576 | 337.542417 |
| Bias (estimate - observed) | -169.597611 | -10.177069 |
| Mean absolute relative error | 13.365084% | 17.132190% |
| Maximum absolute relative error | 27.322015% | 24.394841% |

The auxiliary scenario worsens MAE, RMSE and mean relative error on the exact same sample despite smaller mean bias and max relative error. Both conserve total mass. This is a useful counterexample to more complicated methods being intrinsically more accurate, not a general performance claim. Full source geometric classification area 7,979,390.049573771 m² vs total source area 7,979,390.0495737735 m²; tiny remaining 2.532e-9 m² is numerical tolerance, not discarded real region.

## Tests
```sh
python -B -m unittest discover -s tests -v
python -B evaluation/acquire_validation_sample.py <public-dir>
python -B evaluation/acquire_count_grid.py <public-dir>/source.geojson <public-dir>
python -B evaluation/paired_method_validation_browser.py <out-dir> <public-dir> --chromium <chrome>
```
- Six additional focused tests (synthetic known estimates, unmatched and zero observation denominators, no coverage NULL, missing one model counterexample, no observations numeric-only, stale source/config and byte-equal re-open, grid direct auxiliary and existing single model). Windows **168/168 full suite**.
- Actual Chrome public count-grid upload, same sample and independent arithmetic, common error scales, map mode switching, ranked row selection, output JSON/CSV/GeoJSON read-back, byte-identical reopen, no-observation has null metrics, source or parameter change locks, 390px Chinese no document overflow, 0 JavaScript errors/external browser requests. Direct checked grid auxiliary mask synthetic test: uniform MAE40 vs weighted MAE10, both same 1-target sample, no re-upload of support; source/target exact fingerprints. Earlier standalone observation and grid workflow browser regression passed. [Structured summary](../evaluation/paired_method_validation_summary.json).
- No statistical inference or significance testing (n=4 real, n=1 synthetic), no automatic raster auxiliary weights, no original expert export contract migration. Next: systematic sensitivity over multiple defensible choices and actual independent reference datasets rather than fitting to target observations.
