# G4.2 Spatial Review Reliability & Navigation · Sanitized Verification Summary

- **Branch**: `feat/gc-inspector-spatial-review-reliability-1`
- **Baseline**: `feat/gc-inspector-geometry-first-spatial-review-1` (`f02140bef1cd1f8c1fcf0ee0e5845056c8da417b`)
- **Status**: `READY FOR OWNER REVIEW` (not merged, not released, G3 and G4.1 preserved)
- **External API calls**: `0` (offline local-only execution verified)

## Issues Reproduced & Fixed

1. **P0 · Review loss on identical snapshot re-run**
   - *Root cause*: `Check spatial correspondence` called `accept(data, true)`, setting `restore = true` which bypassed `!restore && nextSha === prevSha` review preservation and silently cleared `reviews` and `selected`.
   - *Fix*: Separated `restore` from `syncSettings` in `accept(data, {restore, syncSettings})`. Same-snapshot recomputations preserve all review states, notes, and valid selected case. Added an explicit unsaved-review confirmation dialog (`#unsavedDialog` with Save project first / Continue without saving / Cancel) before changing sources, recomputing a stale/modified configuration, clicking **Refresh profiles** / **Explore fields**, or opening another project. Changed-snapshot recomputations archive prior reviews as sealed read-only `history` inside saved projects, evidence JSON, and Markdown exports, surviving Save → Reload → Reopen → Rebind without ever transferring to the new snapshot.
2. **P1 · Map ↔ Paginated list synchronization (>200 cases)**
   - *Root cause*: `#list` rendered only the first `listLimit` (200) items, so clicking case #201, #501, or the last case on the map updated `#side` without showing or highlighting the case in `#list`.
   - *Fix*: Switched `#list` to windowed pagination (`PAGE_SIZE = 200` with `← Prev` / `Next →` controls outside `#list`). Clicking any matching case on the map automatically jumps to its page, renders it in `#list`, highlights `aria-current="true"`, and scrolls it into view. When the map-selected case is excluded by an active filter, filters are never silently cleared; instead `#listNotice` explains the exclusion and offers an explicit **Clear filters & locate in list** action. `evaluation/g42_browser.py` uses Canvas `isPointInPath` interior sampling to avoid hitting adjacent buildings on irregular polygons.
3. **P1 · Cross-platform floating-point drift in `evaluation/verify_baseline.py focused` (line 198)**
   - *Root cause*: Line 198 compared the live `evidence_packet` against the frozen JSON using exact Python `==`. Across Windows MSVC and Linux glibc PROJ/GEOS builds, the five computed overlap scalars inside `strongest_pair` (`iou`, `intersection_m2`, `alkis_overlap_ratio`, `osm_overlap_ratio`, `area_difference_m2`) can differ by ~`1e-12` for ratios and ~`3.61e-9 m²` for area differences on ~400 m² polygons.
   - *Fix*: Added `assert_evidence_packet_equivalent` in `evaluation/verify_baseline.py`, keeping exact equality for all structure, keys, types, booleans, strings, integers, and non-geometry floats (`verified_unit_expression`, `main_rule`, attribute values) while permitting `rel_tol=1e-9, abs_tol=1e-9` on overlap ratios and `rel_tol=1e-9, abs_tol=1e-7` (0.1 mm²) on area metrics inside `strongest_pair`. All frozen files and SHA-256 `HASHES` remain completely untouched.

## Clean-Environment Verification Matrix

Executed in a clean repository-local `.venv` (Python 3.12, `requirements-generic.txt`, `PROJ_NETWORK=OFF`, no `PYTHONPATH`):

| Suite | Command | Result |
|---|---|---|
| Full unit regression (44 existing + 8 G4.2) | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` | **52 / 52 PASS** |
| Historical + frozen baseline check | `.\.venv\Scripts\python.exe -B evaluation\verify_baseline.py focused` | **PASS focused** |
| G3 Chrome browser regression (4 domains) | `.\.venv\Scripts\python.exe -B evaluation\generic_browser.py <OUT>` | **4 / 4 PASS** |
| G4.1 Chrome geometry-first acceptance | `.\.venv\Scripts\python.exe -B evaluation\g41_browser.py <OUT>` | **PASS** |
| G4.2 Chrome reliability & navigation acceptance | `.\.venv\Scripts\python.exe -B evaluation\g42_browser.py <OUT>` | **PASS** (520-case synthetic + real local Beijing CMAB/OSM 2,336-case) |

## Real-Data Note (Sanitized)

The 2,828 / 514 Beijing CBMF v2 files were not present on this machine. Local real-data browser verification used the licensed Beijing CMAB (2,140 valid polygons, CC BY 4.0) + OSM (335 valid polygons, ODbL 1.0) GeoPackage pair (`2,336` total review cases: `135` candidate components + `2,201` no-candidate records; `139` threshold candidate pairs; `191` positive-area intersecting pairs). All P0/P1 checks (same-snapshot review preservation, map selection of cases #201 / #501 / #2336 in paginated list DOM, filter-exclusion notice without silent filter reset, unsaved-review guard dialog, threshold-change historical archive, stale export block, and save/reopen/rebind) passed with `0` external API calls.
