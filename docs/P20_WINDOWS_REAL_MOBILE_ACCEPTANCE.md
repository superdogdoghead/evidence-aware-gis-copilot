# P20 — Windows and real-data/mobile acceptance

**Status: READY FOR OWNER REVIEW; independent candidate, not release.** Parent: P19 `10229e1e49a4973802ace8e6462ecfc683f067cb`. This is a reliability/usability iteration, not a new GIS method.

## Two defects reproduced and fixed

1. **Windows polygon evidence ZIP was blocked.** The real NYC desktop workflow reached review and then no download arrived. A full P19 Windows test run independently reproduced eight errors in ZIP generation/reception: `PermissionError [WinError 32]` during cleanup of the temporary `scope.gpkg`. The SQLite connection context manager commits or rolls back but does not close the file. `portable_qgis_project` now explicitly closes its read connection before temporary directory cleanup. New cross-platform test checks connection closure on both success and malformed database failure. ZIP schemas, GIS tables, geometry and scientific interpretation unchanged.
2. **Mobile review canvas controls were clipped.** On the real NYC polygon result at 390×844, an inner fixed-height article trapped the bottom map controls and queue. In polygon result mode only, phones now use document scrolling, a 280–340 px map stage and a contained toolbar. The measured map grows from 230 to 320.72 px, with zero internal article scroll and every displayed toolbar button inside the article/stage. Actual touch taps on zoom in/out, fit-filtered and a uniquely hit footprint, plus queue selection, passed. Desktop canvas stays 410 px; no extra click or workflow stage.

Windows test-only corrections: ZIP fixture creation must inject a raw backslash into both headers because Windows ZipInfo normalizes it on write; all production safety checks unchanged. Old Chinese browser acceptance now follows the actual compact UI (open setup and attribute guidance, explicit historical-review continuation, await recomputed snapshot, current labels, UTF-8 project bytes). Existing safety and semantic assertions remain.

## Real data replay (existing exact local inputs, no acquisitions)

Windows Chrome 159.0.8154.113, Python 3.12; PROJ_NETWORK=OFF; loopback server budget 0. No external requests or JS page errors on the new harness routes. Real public sources were verified using retained predecessor evidence and file fingerprints before use and rechecked unchanged after use. No real data, local paths, screenshots, logs, ZIPs or private researcher notes included in this commit.

| Check | Actual observation |
| --- | --- |
| NYC polygon baseline | 39 municipal + 58 OSM polygons, 57 cases, 66 positive-area intersections, 40 accepted candidate edges. Independent Shapely/pyproj graph matched all component member sets, not just totals. |
| Review categories | 18 no candidate, 1 complex, 31 one-to-one with cues, 7 without cues. These are review clues, not missing-data or identity labels. |
| Browser | EN desktop 1366×768; EN/ZH touch-emulated mobile 390×844. Invalid upload → valid pair → zero current blockers → linked map and queue → review note → recorded run → ZIP → independent 8-member hash check → exact verified project download → reopen historical → exact source rebind → same fingerprint and review in all three sessions. |
| Polygon snapshot | `4493ae9059e23638effd1d22093aaa33779c91adf47430eae6d90938fac211de` matches the earlier retained Windows NYC run exactly. |
| Point workflow | 102 OSM points / 39 municipal polygons, radius 25 m: 47 internal, 14 review, 41 unmatched, zero invalid. EN/ZH mobile filtered review, fit, note, JSON export pass; same SHA `6197ad508a2ae6c88e544311b1a936f20907d764e69c4fbc9bdfeb753fd2e756`. Prior point and polygon source representations have distinct byte hashes; no claim that they are the same byte file. |

## Frozen Flensburg public case

Exact **dec29-residential** pack (the existing Windows three-file pack, not dec29-expanded-residential and not a teaching fixture) verified against the allowlist. Real browser desktop uses server's exact allowlisted local inputs. Touch-emulated mobile explicitly selects the same three files; a same-name byte mutation is rejected before computation. Maps, charts, cell drilldown, repeat ZIP, and evidence reception pass; full archive is locally verified (29 nested members), no external requests. Independent native raster + original CSV scan checks all 423 estimates and three model metrics, conservation, and 159 unpublished slots.

- 300 expected, 141 published, 93 zero, 48 positive; 159 unpublished, zero reported-missing. Fine sum 330 and official coarse sum 376, difference −46. All model allocations conserve 330 over the published support.
- Uniform / residential density / square-root density MAE 2.560959 / 2.387288 / 2.410620; RMSE 3.544756 / 3.374078 / 3.383719. Not independent ground truth or measured heat demand.
- Research chain SHA `1c62d9d167a2c8fc5db12e7f4ccff25921f807105d1753deadecf61432c99d8c` unchanged from pre-fix Windows run. After the fix, repeat desktop and mobile archives byte-identical SHA `9b0da317b4e79c9980774301579568b3eb927a2a3723229576a4f732ee3aaae2`. Relative to pre-fix archive, only outer manifest/parent archive digests and each parent manifest's code hash for `generic_qgis_project.py` changed. Every other member byte, including chain, verifies identical. Do not equate this pack's fingerprint with the earlier expanded pack.

## Regression gate

- P19 pre-fix full Windows run: 255 tests, 8 errors, 1 skipped (symlink unavailable). P20 final: **256 run, 255 passed, 1 platform capability skip, zero failures/errors**. Focused frozen verification PASS.
- Existing P19 bilingual synthetic end-to-end rerun on Windows PASS, including tampered ZIP refusal, exact verified download/rebind, linked record invalidation and controlled version 1 changed/188 unchanged with prior note isolated. Windows synthetic snapshot is `84858dc6182141330f4248a4196bd246a6d078c5ab20e8710c9ef29c2fe11f47`; no claim of cross-platform byte-identical fingerprint with the earlier Linux run.
- Legacy Chinese acceptance PASS: localized controls and AOI binding, exact EN/ZH project/Markdown/CSV equality, GPKG user-table equality, note retention, refusal on invalid AOI, pending mapping, source field names, no overflow and no API calls.
- New harnesses: `python -B evaluation/p20_real_mobile_browser.py OUT NYC_PAIR NY_POINTS CHROME` and `python -B evaluation/p20_flensburg_browser.py OUT PACK CHROME`. The NYC harness requires the explicit predecessor sample SHA-256 values; the Flensburg harness accepts either exact registered pack. They never fetch inputs or substitute a new data set.

## Limits and next step

No native QGIS GUI re-open on Windows in this pass, no actual phone hardware test, no all-browser/device compatibility or human-time savings claim, no full private thesis reproduction or commercial validation. Earlier independent QGIS 3.40.6 verification remains separate. Next gate: owner performs the very short workflow with their own authorized data, opens exported review.qgs in QGIS, and checks whether the evidence/decision/reopen workflow genuinely saves work; only then consider a release integration. No main merge or release.
