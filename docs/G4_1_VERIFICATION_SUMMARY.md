# G4.1 Geometry-first Spatial Review · Sanitized Verification Summary

- **Branch**: `feat/gc-inspector-geometry-first-spatial-review-1`
- **Baseline**: `feat/gc-inspector-generic-research-workspace-1` (`8d4cde484c6520eda30baa02ca323608acec8d84`)
- **Status**: `READY FOR OWNER REVIEW` (not merged, not released, G3 preserved)
- **External API calls**: `0` (offline local-only execution verified)

## Scientific & Terminology Guardrails

- **Threshold spatial correspondence share** (`threshold_correspondence_rate` = in-scope geometries belonging to ≥1 threshold candidate component ÷ in-scope geometries) is **not** entity match accuracy.
- **Geometric overlap** does **not** establish that two records represent the same real-world entity.
- **No-candidate records** are **not** proof of missing data.
- In **geometry-only mode** (`0` field mappings), attribute evaluations are `0` and `disagreement_rate` is `null` / `N/A` (never `0%`).

## Clean-Environment Verification Matrix

All checks were executed in a clean repository-local `.venv` (Python 3.12, `requirements-generic.txt`, `PROJ_NETWORK=OFF`, no `PYTHONPATH` and no dependency on temporary directories or prior worktrees):

| Suite | Command | Result |
|---|---|---|
| Clean startup | `pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Port 8786` | HTTP `200` on `/` and `/generic` |
| Unit regression + G4.1 pure-geometry tests | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` | **44 / 44 PASS** |
| Historical + frozen baseline check | `.\.venv\Scripts\python.exe -B evaluation\verify_baseline.py focused` | **PASS focused** |
| G3 Chrome browser regression (4 domains) | `.\.venv\Scripts\python.exe -B evaluation\generic_browser.py <OUT>` | `forest`, `land`, `building`, `energy` **PASS** |
| G4.1 Chrome geometry-first acceptance | `.\.venv\Scripts\python.exe -B evaluation\g41_browser.py <OUT>` | `synthetic`, `zero_candidates`, `empty_scope`, stale-export block, reopen/rebind **PASS** |

## Synthetic Acceptance Summary (`evaluation/g41_browser.py`)

- **Multi-relation synthetic fixture** (7 primary, 7 comparison; default thresholds `min_area=4 m²`, `iou=0.50`, `larger=0.65`, `smaller=0.10`):
  - Intersecting pairs: `7` raw (`6` positive-area, `1` boundary-only); `6` threshold candidate pairs (`0` below-threshold positive-area).
  - Candidate components: `4` (`2` one-to-one including `1` weak-overlap IoU < 0.50, `1` one-to-many, `1` many-to-one, `0` many-to-many).
  - Total review cases: `8` (`4` candidate components + `4` no-candidate records).
  - Attribute evaluations: `0` (`disagreement_rate: null`).
  - Stale snapshot check: modifying `iou` from `0.5` to `0.9` switches panel to `Historical`, disables review editing, and blocks `Deliver` export until recomputed.
  - Empty-scope check: filtering primary to a non-existent group yields `in_scope = 0`, `excluded_total = 7` (`scope_filter: 7`), `threshold_correspondence_rate = null`, `one_to_one_rate = null` without error.
  - Reopen & rebind check: saved project reloads as `sources unavailable`, rebinds both original files to identical snapshot `sha256` with review notes preserved.
- **Zero-candidate synthetic fixture** (disjoint polygons):
  - `0` raw intersecting pairs, `0` threshold candidate pairs, `0` candidate components, `2` no-candidate records, `0` attribute evaluations, `disagreement_rate: null`.

## Sanitized Local Real-Data Cross-Check (Beijing CMAB + OSM)

No raw geometries, attributes, or local filesystem paths are stored in this repository. The 2,828 / 514 CBMF v2 files referenced in earlier G3 notes were not present locally; instead, licensed public Beijing building extracts were verified locally via `evaluation/g41_browser.py <OUT> --real-data <PRIMARY_GPKG> <COMPARISON_GPKG>` and cross-checked independently with Shapely:

- **Inputs (sanitized metadata)**:
  - Primary: `cmab_beijing_buildings.gpkg` (layer `cmab_buildings`, CC BY 4.0, SHA-256 `3e4793f704ada18934befcbff658afd4fb1a182ee65c454b669872189fcd7ce2`, `2,140` valid polygons)
  - Comparison: `osm_beijing_buildings.gpkg` (layer `osm_buildings`, ODbL 1.0, SHA-256 `750e5eb113b8e822184a5f44fe755851de2860e94e246887c43b58c28457d85a`, `335` valid polygons)
- **Default-threshold results (100% match with independent Shapely calculation)**:
  - Raw intersecting pairs: `191` (`191` positive-area, `0` boundary-only)
  - Threshold candidate pairs: `139` (`52` positive-area pairs below threshold)
  - Candidate components: `135` (`131` one-to-one, `2` one-to-many, `2` many-to-one, `0` many-to-many; `34` weak-overlap 1:1, `93` competing-below-threshold flags)
  - No-candidate records: `2,201` (`2,003` primary, `198` comparison — not proof of missing data)
  - Total review cases: `2,336` (`135` candidate components + `2,201` no-candidate records)
  - Primary threshold spatial correspondence share: `137 / 2,140` (`6.40%` in threshold candidates; `131 / 2,140` = `6.12%` in 1:1) — not entity match accuracy
  - Comparison threshold spatial correspondence share: `137 / 335` (`40.90%` in threshold candidates; `131 / 335` = `39.10%` in 1:1) — not entity match accuracy
  - Attribute comparison: `0` mappings, `0` evaluations, `disagreement_rate: null` (`N/A`, not `0%`)
  - Stale snapshot invalidation, save/reopen/rebind snapshot `sha256` identity, and Markdown/JSON export: **PASS**
  - External API calls: `0`
