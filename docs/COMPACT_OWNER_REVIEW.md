# Compact owner-review candidate

This candidate changes presentation only. It does not add an analysis method or change geometry, semantic validation, decision handling, evidence hashes, CSV/JSON/GeoJSON/GPKG export or main. It builds on the reviewed attribute-transfer candidate.

## Workspace

- Compare polygons: retain the existing three-panel GIS review, folding optional rationale behind native keyboard-accessible summaries. The limitation on inference/identity remains visible.
- Point/polygon, area and attribute transfer: left data/rules, middle interactive map, right current evidence and review queue on desktop (1200 px and above). Narrow displays stack panels; side panels independently scroll on desktop. Secondary methods, raw evidence and longer descriptions expand on demand. Existing risk notices, source semantics, required declarations and history/failed-result locks remain visible; no automatic assignment or export is introduced.
- Attribute transfer: run and clearly labelled synthetic example visible immediately. Empty state provides actual example action. Three primary status counts show proposals, nearby review and blocked/unresolved, with seven precise status categories in expandable details. Target decision, original evidence and delivery remain bound to the same audit. Full declaration is still required. Geometry/ID/attribute conflict remains visible on selected target.
- Local reference context and external site privacy remain explicit. An old location link display/resize loop reproduced in the predecessor was prevented by reserving the location link row during asynchronous update (hidden and noninteractive while stale). The real reference-browser test passed after the layout-only correction.

## Actual browser comparison

1500 x 1000 Chromium, English initial views, same predecessor and candidate. Counts are visible nonempty rendered text-node characters (exclude native select/input values, closed sections, offscreen and clipped text); this is a descriptive UI measure, not reading-time/efficiency evidence.

| Mode | Visible text characters before / after | Document scroll height before / after |
|---|---:|---:|
| Polygon comparison | 1845 / 1433 | 985 / 985 px |
| Point/polygon | 1341 / 1056 | 1583 / 1108 px |
| Area allocation | 1373 / 1194 | 1706 / 1082 px |
| Reviewed transfer | 1077 / 1147 | 2761 / 1020 px |

Transfer displays more of the actual controls and required next action in the initial viewport, rather than burying them below the fold. It does not reduce initial text-node count; it reduces document height, explanation clutter and uses a real actionable empty state instead of the full blank canvas. Point map top 538→367 px, area map top 467→378 px; the transfer canvas is hidden before data. Real result layout inspected, keyboard summary expansion, language switching, result panes side-by-side, responsive width 390 px, synthetic opening and zero external requests/errors. Reproduce with `evaluation/compact_layout_browser.py OUTPUT OLD_LOCAL_ORIGIN NEW_LOCAL_ORIGIN` after starting separate offline instances. No screenshots or real source data committed.

## Evidence regression

92 unittest tests, frozen focused baseline, viewport math, G3/G4.1/G4.2/G5.1/G5.2, bilingual review, owner UX real and synthetic, point/area real and synthetic, exact result binding and shared preference, point/area drilldown, area/point reference context, real attribute-transfer workflow passed. Reviewer notes, stale-state export block, rerun and exact reopen verified. The older `reference_browser` timed out at the location link in two new and one predecessor runs, while the link had an actual calculated href but remained hidden. After reserving the link row the unchanged reference-browser script passed with 132 local reference features, no external requests and unchanged snapshot. This is not a field/operator efficiency study.

Real case evidence: NYC OTI Building Footprint points (https://data.cityofnewyork.us/d/u9wf-3gbt), NYC OTI Building Footprints (https://data.cityofnewyork.us/d/5zhs-2jue), © OpenStreetMap contributors (https://www.openstreetmap.org/copyright), and U.S. Census Bureau Census 2020 TIGERweb. Transfer: 43 points / 39 target polygons; 32 accepted compatible proposals and 7 unresolved; same-source withheld recorded years recovered exactly for accepted proposals. Not independent ground truth or verified building age. Audit SHA `dc8223d9d48c0eaa4de4608f7277ee8c2c17a373fbbcea3dd5d3bfb4e215b059`, decision SHA `b1f4a86b3ba3b920a033523aef490fa3a000ab81a335c55d0f31646cb8149607`, derived SHA `26c9bde28563d44d990fc5e259ea2362ad34163da94e0069d4d35c159fd07e37` unchanged. Point audit SHA `f44af6f28f529e2e529b3a1005828b97b9a791bf7350413b6091593a4fe32203`. Area source total 8415 = estimated allocation 5683.724014271155 + uncovered remainder 2731.2759857288447; audit SHA `0dd019ad205e92b5ef8f44d2eab3eb0c5b2eaef28279355abf10e67757d368e6` unchanged. Estimates are not observed target population.

## Owner review (5–10 minutes)

1. Open `/attribute-transfer` in the candidate local instance. Choose Chinese if preferred. Click synthetic example without loading files. Inspect one proposal, one conflict and an unowned nearby candidate on the map/right side. Confirm the review cannot be exported before explicit decisions. Open detailed status counts and method/rules; original information remains accessible.
2. Open `/point-review` or `/area-allocation` and try a synthetic example. Inspect map and result simultaneously. Filter, click a case and zoom; change point meaning or total field and check old evidence is history-only and export is blocked. Open method details and check that risk and privacy remain visible.
3. For real data use the public samples in the previous review directories; cite original producers. Open `/generic`, try the two provided datasets, expand optional rationale, map location/reference settings and verify report output.
4. Check whether each screen makes the next action obvious, whether map/right panel space is sufficient, and what should be collapsed further. At 390 px the panels stack rather than maintaining three columns. The declaration still takes multiple fields; it is not optional. No claim has been made that this replaces QGIS or improves actual professional user speed.