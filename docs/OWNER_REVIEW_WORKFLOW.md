# Owner-review candidate · spatial QA workflow

**Status: automated review candidate; owner acceptance still pending.** This is a narrow G5.2 follow-up from `b768b1701e08e0cefd75a2b8b0ff6b7d200a6651`. It does not merge or release any candidate, introduce AI interpretation, or change the spatial engine, snapshot model, or GIS export calculation.

## Why this change

Before: the G5.2 UI opened a geometry-first result with a small muted map and a dense quality/preflight summary above the selected case, so a user had to scroll to see the case or add a review. The case filter did not visibly highlight its current subset across the map.

After: four clickable case-count cards (all, spatial review cues, no threshold candidate, recorded reviews) use the existing filters. A focused map layout hides only the settings column and restores it on request; the current filtered subset can be highlighted without altering case selection/export. The selected case shows its actual member counts and, only for one accepted 1:1 pair, rounded IoU/overlap/original footprint areas. Review status and notes are before dense evidence details; preflight and full facts remain available. Historical states are labelled, and shortcuts disabled until recomputation/rebinding. None of the counts measures identity, completeness or accuracy.

## Owner acceptance (approximately 10–15 minutes)

1. On this candidate, follow [Inspector startup](../INSPECTOR_QUICKSTART.md). Open `/generic` with local budget 0. Open the two local polygon layers (sample instructions below, or the user's authorized Beijing data). Click **Check spatial correspondence**. The first map and result should appear with the four review count cards and original outlines.
2. Click **Focus map** to enlarge the canvas. Click **Spatial review cues** and toggle highlighted cases, then **No threshold candidate**. Click **Zoom to case**. Confirm that selection, map outline and case details refer to the same record; a no-candidate case does not claim that a real-world building is missing.
3. Click **All cases**, choose one 1:1 candidate and confirm that IoU/overlap/individual areas are legible, with original geometry outlines; `Overlap & members` exposes exact values. Try a complex case, which must not display a fake aggregate single-pair IoU. Confirm the settings column can be restored.
4. Return to the flagged case. Choose **Needs investigation**, write a short question about source date/coverage/object definition, and click **Deliver → Save project**. Also save Markdown/Evidence JSON if appropriate for local use. Refresh, reopen the JSON; no sources should be available yet, so the review is read-only. Reopen the original files from Import and **Rebind saved project**. Confirm the saved case, note and snapshot identifier are identical.
5. Re-select **No threshold candidate** and export **Current filtered cases → GeoPackage** and CSV. Compare the features and case identifiers in QGIS; no candidate-pair row may reference a feature outside the export. For attributes, try an unrelated field suggestion: it must remain pending/unverified, and 0 comparable is N/A, not 0% disagreement.
6. Report one thing that was hard to understand, one action that was hard to locate, and any wrong result. The owner need not be a QGIS expert; this acceptance focuses on comprehensible evidence, a completed review and a usable export. Specialist verification remains separate.

## Public-source case, observed 2026-12-28

An explicit offline app session used NYC OTI Building Footprints (official public data) and OpenStreetMap `/api/0.6/map`. Acquisition is separate and only performed by the explicit utility below. Fixed WGS84 area: `-74.009,40.676,-74.005,40.679`. Exclude invalid polygons and geometries not fully contained; OSM includes only valid closed building-tagged ways, not relations; the OSM extract contained zero building-tagged relations. No inferred identity or completeness measure. The data sources are separately licensed; screenshots and extracted data must carry NYC OTI and © OpenStreetMap contributors attribution and comply with the applicable terms. The repository does not include raw sources, derived geometry, output project or captures.

- [NYC Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue) · [NYC Open Data terms](https://data.cityofnewyork.us/stories/s/Terms-of-Use/k9k7-3cje)
- [OpenStreetMap copyright and licence](https://www.openstreetmap.org/copyright)

Run once on a fresh output directory with network access; then turn off network for the app browser evaluation:

```powershell
.\.venv\Scripts\python.exe -B evaluation\acquire_nyc_review.py --out data\nyc-review
$env:PROJ_NETWORK = 'OFF'
.\.venv\Scripts\python.exe -B evaluation\review_workflow_browser.py data\nyc-review-results data\nyc-review\nyc-primary.geojson data\nyc-review\osm-reference.geojson
```

Optional `GIS_BROWSER_EXECUTABLE` points to an installed Chromium binary. The test routes non-local browser requests to abort. Raw inputs have SHA-256 manifests; if re-acquired later, counts can change. The observed input extraction retained 39 of 56 NYC source records and 41 of 58 OSM building-tagged ways. Independent exhaustive Shapely intersections in the app-declared local equal-area CRS gave **65 positive-area intersections, 40 threshold candidate pairs, 0 primary and 1 comparison no-candidate records**; app values exactly agreed. 39 candidate components and one no-candidate case gave 40 cases. 33 displayed spatial-review cues include weak/complex/competing/no-candidate flags, not 33 confirmed errors. One flagged case saved/reopened/rebound at identical snapshot `1de9e68b3c39adc28eec1177df1702ccf61683b7f5937186b2043f6561aaeff7`; review note and filtered GPKG closure verified, external API calls zero.

The local test generated three genuine UI captures (overview, a selected no-candidate review, delivery) plus Markdown/GeoPackage; none is a mock. For a portfolio, use the actual map-focused overview and the selected-case view with a short source attribution caption and describe this as a small research QA demonstration, not production coverage or match accuracy. Obtain approval before sharing any source-dependent captures.

## Automated verification in independent Linux environment

- 64/64 original Python unit tests, `verify_baseline.py focused`: PASS.
- G3 (forest, land, building, energy), G4.1 (including narrow viewport), G4.2 (520-case pagination and same-snapshot history), G5.1 (AOI/export), G5.2 (preflight): PASS in offline Chromium on synthetic fixtures.
- New review workflow: PASS with real NYC/OSM extracts, including focused layout width, filtered overlay and selector parity, visible review form, unchanged snapshot and reopened review, and GeoPackage SQL pair closure.
- Original Beijing data not available on this cloud computer; its prior author-side G5.2 testing has not been rerun. Human GIS expert/owner acceptance and QGIS interactive acceptance have not been performed. No UI mock is presented as a completed user test.
