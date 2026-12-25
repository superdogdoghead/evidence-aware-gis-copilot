# G5.1 Common Study Area (AOI) & GIS-ready Review Delivery · Sanitized Verification Summary

- **Branch**: `feat/gc-inspector-aoi-gis-delivery-1`
- **Candidate Baseline**: `feat/gc-inspector-spatial-review-reliability-1` (`476e6fefb13ec7030fe4f47d3693e3e20154ba53`)
- **Status**: `READY FOR OWNER REVIEW` (standalone candidate; not merged to `main`, no release created, G3/G4.1/G4.2 preserved)
- **External API calls**: `0` (offline local-only execution verified)
- **QGIS Manual Acceptance**: **NOT RUN** (QGIS is not installed in this environment; GeoPackage layers, CRS, tables, record counts, field schemas, and valid geometries were verified via OGC SQLite metadata + `ingest.read_gpkg_layer` + Shapely).

## Implemented Capabilities

1. **Explicit Common Study Area (AOI)** (`generic_aoi.py`, `generic_comparison.py`, `generic_snapshot.py`, `generic_workspace.py`, `inspector/generic.*`, `inspector/map.js`)
   - Preserves default **All sources** mode and identical snapshot hashes.
   - Supports importing an explicit Polygon/MultiPolygon GeoJSON AOI (with optional EPSG override) or drawing a map rectangle projected to explicit `OGC:CRS84`.
   - Strictly validates geometry topology (`is_valid`, positive area, non-empty, closed rings), CRS, and units; rejects invalid/empty/non-polygon/unconfirmed-CRS inputs without silent repair or CRS guessing.
   - Applies the same projected AOI to both layers under `positive_area_intersection_full_geometry`: excludes outside and boundary-only-touching features, retains full unclipped original geometries for admitted features (preserving exact IoU), and flags boundary-crossing cases (`crosses_aoi_boundary`).
   - Binds AOI geometry, CRS, units, admission rule, and SHA-256 into snapshot configuration and metadata; changing AOI invalidates prior snapshots, preserves save/reopen/rebind and historical review contracts, and explicitly states that features outside the AOI, no-candidate records, and coverage differences are not proof of missing data.
2. **GIS-ready Review Delivery** (`generic_export.py`, `generic_workspace.py`, `inspector/generic.*`)
   - Adds **Export review layers (GIS)** supporting **GeoPackage (`.gpkg`)** and **CSV** (`review-features`, `candidate-pairs`), selectable between **All cases** and **Current filtered cases** with live case/feature counts.
   - GeoPackage writes standards-compliant OGC GeoPackage 1.3 tables: `primary_review`, `comparison_review`, `study_area_aoi` (when AOI active), and `candidate_pairs` (`attributes`), preserving each layer's original valid geometry in its explicit source CRS without duplicating or merging identities on 1:N / N:1.
   - Exports only required review fields (`source_role`, `source_layer`, `source_crs`, `native_source_id` preserving strings & oversized integers, `feature_uid`, `case_id`, `relation`, `warnings`, `crosses_aoi_boundary`, `review_state`, `review_note`, `snapshot_sha256`, `aoi_sha256`, `export_scope`) with no unrelated raw attributes and CSV formula-injection neutralization.
   - Preserves Project JSON, Evidence JSON, and Markdown exports; stale snapshots remain blocked from all exports.

## Clean-Environment Verification Matrix

Executed in a clean repository-local `.venv` (Python 3.12, `requirements-generic.txt`, `PROJ_NETWORK=OFF`, no `PYTHONPATH`):

| Suite | Command | Result |
|---|---|---|
| All unit tests (52 prior + 4 G5.1 suites) | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` | **56 / 56 PASS** |
| Historical + frozen baseline check | `.\.venv\Scripts\python.exe -B evaluation\verify_baseline.py focused` | **PASS focused** |
| G3 Chrome regression (4 domains) | `.\.venv\Scripts\python.exe -B evaluation\generic_browser.py <OUT>` | **4 / 4 PASS** |
| G4.1 Chrome acceptance | `.\.venv\Scripts\python.exe -B evaluation\g41_browser.py <OUT>` | **PASS** |
| G4.2 Chrome acceptance (incl. A→B→A→B & history) | `.\.venv\Scripts\python.exe -B evaluation\g42_browser.py <OUT>` | **PASS** |
| G5.1 Chrome acceptance (AOI + GPKG/CSV + rebind) | `.\.venv\Scripts\python.exe -B evaluation\g51_browser.py <OUT>` | **PASS** (synthetic + local Beijing CMAB/OSM) |

## Sanitized Local Real-Data AOI & GeoPackage Cross-Check

The 2,828 / 514 Beijing CBMF v2 files were not present locally; local real-data verification used the licensed Beijing **CMAB** (`cmab_beijing_buildings.gpkg`, 2,140 valid polygons, EPSG:3857, CC BY 4.0, SHA-256 `3e4793f704ada18934befcbff658afd4fb1a182ee65c454b669872189fcd7ce2`) and **OSM** (`osm_beijing_buildings.gpkg`, 335 valid polygons, EPSG:4326, ODbL 1.0, SHA-256 `750e5eb113b8e822184a5f44fe755851de2860e94e246887c43b58c28457d85a`) pair:

- **All sources**: `2,336` total cases (`135` candidate components + `2,201` no-candidate records).
- **Explicit central sub-region AOI** (`OGC:CRS84`, `3,216,964.2645 m²`, SHA-256 `66c52e6afccf295f...`, 100% match with independent Shapely calculation):
  - Primary (CMAB): `2,140` imported → `347` inside AOI (`1,793` excluded `outside_aoi`, `0` boundary-only, `10` crossing AOI boundary); `22` in threshold candidates (`6.34%`), `20` in 1:1 (`5.76%`), `325` no-candidate.
  - Comparison (OSM): `335` imported → `27` inside AOI (`308` excluded `outside_aoi`, `0` boundary-only, `2` crossing AOI boundary); `24` in threshold candidates (`88.89%`), `20` in 1:1 (`74.07%`), `3` no-candidate.
  - Spatial pairs & cases inside AOI: `28` raw/positive-area pairs, `24` threshold candidate pairs, `22` candidate components (`20` 1:1, `2` 1:N, `0` N:1, `0` N:N; `3` weak 1:1, `8` competing, `10` crossing AOI boundary), `328` no-candidate records, `350` total review cases.
- **Browser-exported GeoPackage read-back**: `primary_review` (`347` rows, `EPSG:3857`), `comparison_review` (`27` rows, `EPSG:4326`), `study_area_aoi` (`1` row, `OGC:CRS84`), `candidate_pairs` (`28` rows), plus filtered export (`333` anomaly cases), CSV formula neutralization, Chinese notes, project save/reopen/rebind with identical AOI snapshot SHA-256, and `0` external API calls.
