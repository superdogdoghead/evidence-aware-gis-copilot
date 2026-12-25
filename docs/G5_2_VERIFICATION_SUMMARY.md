# G5.2 Attribute Comparability Preflight · Sanitized Verification Summary

- **Branch**: `feat/gc-inspector-attribute-preflight-1`
- **Candidate Baseline**: `feat/gc-inspector-aoi-gis-delivery-1` (`6b5ac0fdd09cd9403086ac615b22271cb8a5fccd`)
- **Status**: `READY FOR OWNER REVIEW` (standalone candidate; not merged to `main`, no release created, G3/G4.1/G4.2/G5.1 preserved)
- **External API calls**: `0` (offline local-only execution verified; no LLM calls added)

## Implemented Capabilities

1. **AOI-aware Attribute Preflight** (`generic_preflight.py`, `generic_workspace.py`, `generic_snapshot.py`)
   - Computes per-field diagnostics (inferred types, unit hints, non-null rates, missing/invalid counts, numeric ranges, top categories, cardinality) across all three explicit denominators: **Full layer**, **In scope (AOI + filter)**, and **1:1 candidates**.
   - Binds preflight explicitly via `preflight["binding"]` to active `snapshot_binding`, `configuration_sha256`, and `aoi_sha256`. Stale snapshots are rejected by the `/api/generic/preflight` action and clearly labeled **Stale preflight** in the UI.
   - Emits advisory-only candidate field pairing suggestions (never auto-confirmed, always `confirmation="pending"`, `semantic="unverified"`).
2. **Pre-comparison Statuses & Actionable Guidance** (`generic_preflight.py`, `inspector/generic.*`)
   - Classifies every configured mapping into one of 6 explicit states: `pending_pairing`, `missing_field`, `incompatible`, `needs_definition`, `observe_only`, or `conditionally_comparable`.
   - Reports structured diagnostic reasons (`no_corresponding_field`, `all_missing_in_1to1`, `type_mismatch`, `mixed_numeric_strings`, `unit_unknown`, `unit_dimension_mismatch`, `unit_not_in_registry`, `spatial_object_or_aggregation_unverified`, `temporal_basis_unverified`, `taxonomy_unverified`, `definition_or_conditions_unverified`, `semantic_incompatible`, `zero_one_to_one_candidates`, `observe_method_only`), needed evidence, controlled `metric/1` unit conversion preview, and exact `expected_evaluable_1to1` parity with `compare()`.
   - When 0 evaluations are comparable, prominently shows **0 comparable · N/A** without nudging users to fabricate semantic declarations or treat literal equality as classification accuracy.
   - Appends a deterministic `### 2b. Attribute comparability preflight` summary to Markdown reports without altering existing snapshot hashes, frozen evidence, or G5.1 GeoPackage/CSV export closure.

## Clean-Environment Verification Matrix

Executed in a clean repository-local `.venv` (Python 3.12, `requirements-generic.txt`, `PROJ_NETWORK=OFF`, no `PYTHONPATH`):

| Suite | Command | Result |
|---|---|---|
| All unit tests (57 prior + 4 G5.2 suites) | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` | **61 / 61 PASS** |
| Historical + frozen baseline check | `.\.venv\Scripts\python.exe -B evaluation\verify_baseline.py focused` | **PASS focused** |
| G3 Chrome regression (4 domains) | `.\.venv\Scripts\python.exe -B evaluation\generic_browser.py <OUT>` | **4 / 4 PASS** |
| G4.1 Chrome acceptance | `.\.venv\Scripts\python.exe -B evaluation\g41_browser.py <OUT>` | **PASS** |
| G4.2 Chrome acceptance (incl. A→B→A→B & history) | `.\.venv\Scripts\python.exe -B evaluation\g42_browser.py <OUT>` | **PASS** |
| G5.1 Chrome acceptance (AOI + closed GPKG/CSV) | `.\.venv\Scripts\python.exe -B evaluation\g51_browser.py <OUT>` | **PASS** |
| G5.2 Chrome acceptance (synthetic + Beijing CMAB/OSM All & AOI) | `.\.venv\Scripts\python.exe -B evaluation\g52_browser.py <OUT>` | **PASS** (0 external API calls) |

## Sanitized Real Beijing Preflight Verification (CMAB 2,140 + OSM 335)

The 2,828 / 514 Beijing CBMF v2 files were not present locally; real-data verification used the licensed Beijing **CMAB** (`cmab_beijing_buildings.gpkg`, 2,140 valid polygons, CC BY 4.0) + **OSM** (`osm_beijing_buildings.gpkg`, 335 valid polygons, ODbL 1.0) pair:

- **CMAB `Height` field**: computed `continuous` (`REAL`), `2,140/2,140` non-null (`100%`) in full layer & in scope, `131/131` non-null in 1:1 candidates, range `[3, 74.043]` (median `8.935`), `unit_hints: []`, `unpaired_reason: "no_corresponding_field"` (OSM extract has no height field).
- **Unverified categorical pairing (`Age` ↔ `building`, confirmed without semantic declaration)**:
  - **All sources**: denominators `Primary 2,140 / 2,140 / 131`, `Comparison 335 / 335 / 131`; status `needs_definition` (`taxonomy_unverified`, `temporal_basis_unverified`, `spatial_object_or_aggregation_unverified`, `definition_or_conditions_unverified`); `expected_evaluable_1to1 = 0`, actual `comparable = 0`, `disagreement_rate = None` (`0 comparable · N/A`).
  - **Explicit central sub-region AOI**: denominators update to `Primary 2,140 / 347 / 20`, `Comparison 335 / 27 / 20`; `preflight["binding"]` changes (`0f30a8f7...` → `9c98f565...`); `expected_evaluable_1to1 = 0`, matching actual `comparable = 0`.
