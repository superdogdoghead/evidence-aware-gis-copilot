# P8 — map review navigation

Candidate from P7 217b1464ecd1d0d6555c19ce03c6e4431a221bd3. Presentation-only; no spatial matching, threshold, data-validation, projection, export or evidence algorithm was changed.

## What changes

Polygon QA already had spatial case list, review filters, map hit selection, selected-member outline, zoom and explicit local context/OSM link. P8 adds a concise counted map legend with four mutually exclusive case classes:
- No threshold candidate (red)
- Complex correspondence (amber)
- 1:1 with review cue (purple; weak overlap or competing below threshold)
- 1:1 without review cue (muted teal)

These are presentation classes over existing relation/warning data, not confirmed error severity, identity, data coverage or model confidence. Class counts are case counts (not polygon-member or edge counts), shown filtered/total when the current queue excludes cases. Selecting a legend item changes only the relation filter, preserving review-state and text filters. A valid selected case remains selected; otherwise a relevant record is selected without panning. A map hit prefers cases inside the current filter and does not change the camera. The existing explicit out-of-filter notice remains. Fit filtered uses visible selected-source geometry bounds and is disabled for an empty mapped subset. Keyboard arrows, +/- and Home navigate the local footprint map; the record list remains the keyboard selection path. Threshold sensitivity keeps its separate map legend.

Point QA already had mapped point classification and point/face drill-down. P8 moves a short clickable counted legend above the map, adds distinguishable marker shapes, distinguishes mapped vs total for non-mappable records, and adds fit filtered plus explicit locate-selected-point. A point selected in the list while offscreen is brought into view by minimal pan without zoom change. Map clicks keep the camera unchanged, select and scroll to the linked record. Stale/pending result controls disappear and cannot export. Optional local reference controls are folded into one visible details row; selected local background can be shown/hidden without discarding it. Links to OSM explicitly disclose location/IP sharing and require a user click; no online tiles or external requests.

## Actual offline NYC browser test

Same original municipal polygon GeoJSON 39, OSM polygons 58, and OSM points 102 as P7. Existing public local OSM context contains 132 line/place records (124 lines, 8 points). The actual context was loaded explicitly in both polygon and point workflows, toggled and restored. It is context only, absent from audit or GIS evidence inputs.

| Test | P7 | P8 |
|---|---|---|
| Locate the only complex case and select it | dropdown → list → zoom, 3 actions | legend → fit filtered, 2 actions |
| List-select an actual point outside a deliberately zoomed view | selected, still outside viewport | selected and visible, same scale |
| Point review radius 25 m, filter focus | 14 review points | same 14; fit filtered scale 132133.61 vs P7 fit-all 115867.32 (~14% larger in that fixture) |

Actual map records:
- Polygon 57 cases: 18 no candidate, 1 complex, 31 1:1 cue, 7 1:1 no cue; 50 review cues total, 40 candidate pairs. Actual map hit selected the corresponding queue item, camera unchanged. Selecting a reviewed-only filter then another relation preserved review-state filter and correctly disabled fit for empty subset.
- Point 25 m: 47 eligible interior, 14 review, 41 unmatched, 0 invalid, all 102 mapped. Actual status legend selects list category, fit filtered focuses context, actual map click selects corresponding point without moving camera.

P7/P8 exact signatures:
- Polygon snapshot 4493ae9059e23638effd1d22093aaa33779c91adf47430eae6d90938fac211de
- Threshold JSON 7bebea25a54146d69b099b8b9cb3d74841f1d0b415bbfcdc0fc6251168d5b63e
- Point audit 8990116f042c6e0856c8a441594a1f6c9a306dcff7127a32182e045517d1c177
- Point evidence JSON 8823c367795190c943c336346acb867c746a9c59f7788d06ec15ec92569084fe

The measured interaction count is scripted, not human usability or time saved. The additional map legend/control text is purposeful. In the P6 comparative test at 1280×720, visible polygon characters 1359→1412 and visible map 200311→175359 px; point characters 1042→1123 and map 239260→247913 px due to folded optional context. Threshold and grid visual metrics unchanged. Mobile 390×844 Chinese has zero horizontal overflow; canvas still requires vertical scrolling in dense mobile views. No human performance claim.

## Regression
- 232/232 units, focused baseline PASS.
- Existing P5 polygon browser (including historical binding, deterministic evidence ZIP SHA 5b7b64167e00d7dac56e1ce06f27c641b09d7c5537f41e511043f39db729d5d7 and threshold links 21 vs 41 features) PASS.
- Generic G3 four domains PASS.
- P7 project browser including rerun, isolation and exact rebind PASS.
- P6 actual polygon/threshold/point/grid browser PASS; all five signatures including research chain ZIP exact, no permitted provenance variance needed.
- Existing real point/face drill-down browser PASS (map point/face hit, keyboard face locate, related-point navigation, pan/fit, stale exports blocked and same-result note preserved).
- P8 actual map browser PASS, zero external requests or JS errors; source files are not included in candidate branch.

No release or main merge.
