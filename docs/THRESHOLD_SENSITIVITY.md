# Polygon threshold sensitivity

From **Polygon correspondence & attribute QA**:

1. Open primary and comparison layers; run the spatial check (optional explicit common AOI, scope filters, and field mappings).
2. In Compare, select **Threshold sensitivity** next to the map. The current snapshot is the baseline. Enter one to three distinct alternative schemes, each with explicit IoU and larger/smaller overlap thresholds; the positive minimum intersection area stays fixed. The same source bytes, regional projection, scopes, AOI, and mapping configuration are held fixed. No strategy is automatically selected.
3. Compare candidate-link counts, component relationships (1:1, 1:N, N:1, N:N), individual no-candidate records, and below-threshold competing groups/records. Select an alternative to inspect the map and per-feature transitions. Added/removed links, mixed changes, component-relation changes, and competition changes are not truth/error labels. Turn off the map highlight to return to the baseline review.
4. Save full sensitivity JSON, feature CSV, accepted-link union CSV, or one alternative's WGS84 GeoJSON. Open the identical baseline with identical source layers before reopening sensitivity JSON. The service recomputes and compares the sealed evidence rather than trusting a supplied digest.

## Contract

The existing candidate engine uses:
`intersection_m2 >= min_area_m2 AND (iou >= iou OR (max(left_overlap,right_overlap) >= larger_fraction AND min(left_overlap,right_overlap) >= smaller_fraction))`.
Each scheme is computed through the original comparison engine, not by comparing generated case IDs. Cases can be renumbered when graph topology changes; the stable comparison identity is `(slot, imported key)` bound to source identity/fingerprint. GeoJSON source feature IDs or GeoPackage native IDs are also exported when present; they are not presumed unique across layers. Scenario-local IDs and manual review notes never become cross-scheme decisions. The alternative view deliberately hides baseline editing while the change map is active.

Each scheme records its configuration, snapshot and recomputed result digests; evidence includes exact rules, original baseline identity, source identities, objective, AOI/scope/mapping configuration, analysis CRS, relationship denominators and transitions, accepted-link union with retained/added/removed status, per-feature partner lists, and the canonical SHA-256. Raw non-candidate edge counts are reported even when their rows are omitted from CSV. GeoJSON has one feature per in-scope source record using unclipped original geometry transformed to WGS84, no unrelated source attributes, with the selected scenario and evidence digests. Source and baseline change invalidate results; changing a scenario blocks prior export until recomputation. JSON reopens only against the exact, current baseline and original layers, including a complete recomputation. A report digest is an integrity identifier, not digital signature or external data certification.

Bounds: at most 10,000 imported features, 20,000 intersecting pairs, 20 mappings, and one to three alternatives; sensitivity JSON / GeoJSON capped at 24 MiB. The existing regional projection and candidate computation limitations still apply. The experiment is geometric parameter sensitivity only: neither greater correspondence, fewer unresolved records nor stricter thresholds establish correct real-world entity identity without reference truth. Point search radius comparison is not part of this candidate.

## Independent public-data acceptance

Source samples freshly acquired from [NYC Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue) using the [official ArcGIS service](https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services/BUILDING_view/FeatureServer/0/query?where=1%3D1&geometry=-74.009,40.676,-74.005,40.679&geometryType=esriGeometryEnvelope&inSR=4326&outSR=4326&spatialRel=esriSpatialRelIntersects&outFields=OBJECTID&f=geojson&resultRecordCount=1000), and [OpenStreetMap bbox XML](https://api.openstreetmap.org/api/0.6/map?bbox=-74.009,40.676,-74.005,40.679). OSM © OpenStreetMap contributors, ODbL 1.0; only valid complete closed building-tag ways in the response are used; relations and incomplete ways excluded. This is a local subset, not a fully enumerated inventory. No raw files or private data committed. Actual extract: 56 NYC / 58 OSM features, 88 positive-area intersections, baseline 55 one-to-one and one one-to-many component, one no-candidate record. Counts differ from the earlier smaller sample because this download uses a fresh full bbox intersection query.

| Scheme | IoU | Larger | Smaller | Accepted links | Removed vs baseline | No candidate records |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 0.50 | 0.65 | 0.10 | 57 | 0 | 1 |
| S1 | 0.80 | 0.65 | 0.10 | 57 | 0 | 1 |
| S2 | 0.85 | 0.90 | 0.75 | 31 | 26 | 52 |
| S3 | 0.95 | 0.95 | 0.90 | 11 | 46 | 92 |

For all schemes the minimum area is 4 m². S1 shows why changing IoU alone can have no effect: the coverage OR branch still admits the same links. The actual stable source-ID edge changes and no-candidate counts agree exactly with a separate brute-force Shapely calculation projected using the declared analysis CRS; no ground-truth accuracy is claimed.

Reproduce with locally downloaded public data using `python -B evaluation/threshold_sensitivity_browser.py OUTPUT NYC_RAW.geojson OSM.xml --chromium CHROME_EXECUTABLE`. The script uses a separate offline loopback server and real Chromium, including upload, threshold comparison, selected scenario map, original note preservation, CSV/JSON/GeoJSON, byte-equal JSON reopen, stale threshold/baseline lock, Chinese/English and 390 px overflow check. Browser requests outside the application are intercepted; JS errors are checked. Inputs can change over time, so report assertions use independent calculation rather than a frozen sample count. Current extracted SHA-256: NYC `5e872baa1b204410d3290a18bd68aec5fcb1dd77fd4304d899303054a4b8fd1b`; OSM `a973cef285c9b993a7d15aa038ea5280cf5c23b49d4d5decb08231db1f86151d`.

Cloud Linux browser and unit-test acceptance; Windows desktop was disconnected during this iteration and this candidate was not deployed there. No changes to main, release, or prior local service.
