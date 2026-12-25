# G6.1 — Professional Workflow UX Polish Verification Summary

- **Branch**: `feat/gc-inspector-ux-polish-1`
- **Baseline**: `feat/gc-inspector-attribute-preflight-1` (`b768b1701e08e0cefd75a2b8b0ff6b7d200a6651`)
- **Scope**: Usability polish only. Zero changes to spatial matching algorithms, default thresholds, AOI admission math, snapshot hashing, scientific semantics, frozen evidence, or GeoPackage/CSV relational closure. Zero LLM additions. Zero external API calls.

## Implemented Improvements

1. **P0-1 — AOI configuration on `1 Import` & clean empty state**
   - `#aoiPanel` moves into `#aoiSlotImport` once both polygon layers are loaded, allowing direct AOI GeoJSON upload (or explicit map-rectangle guidance if map preview is not yet loaded) before the first `Check spatial correspondence` click.
   - Eliminates the forced initial All-sources recomputation (1 computation instead of 2 to reach AOI results).
   - Removes `#demoWrap` (including the residual synthetic demo caption) as soon as a user selects a local file.
2. **P0-2 — Scannable Attribute readiness field cards**
   - Replaces narrow multi-column inventory tables with compact expandable `.field-card` rows (`white-space: nowrap` on status badges and field types, zero mid-word wrapping across 1440×940 and 390×844 viewports).
   - Summary row highlights field name, `No counterpart` / `Has pair/hint` badge, primary type, and in-scope valid %.
   - Expanding a card preserves all three denominators (`Full`, `Scope`, `1:1`), missing/invalid counts, unit hints, range/top values, and ambiguity notes. No semantic confirmation is automated.
3. **P1-3 — Triage-first review panel & persistent accordion state**
   - Selecting a case in the list or map places `Selected case` + `Review` status/notes at the top of `#side` (immediately visible without scrolling) and default-collapses `Quality summary` and `Attribute readiness`.
   - Manual expand/collapse actions on `#summaryPanel` and `#preflightPanel` persist across case switches and re-renders.
4. **P1-4 — Standalone Summary Markdown export**
   - Adds `Summary Markdown` (`kind="summary_markdown"`, `generic-summary.md`) bound to the exact active snapshot (provenance, CRS, AOI, spatial thresholds, 3-denominator spatial counts, attribute comparability preflight summary, reviewed cases with evidence IDs, and historical archive count).
   - Enforces the same stale-snapshot rejection as Full Markdown / Evidence JSON / GPKG / CSV.
5. **P1-5 — Explicit active filter & feature counts in `4 Deliver`**
   - Displays `#exportFilterState` (active Relation / Review / Search filter and matching case count) alongside `#exportCount` (exact cases, primary features, and comparison features to be exported).

## Verification Results

### 1. Automated Unit & Baseline Tests
- `python -m unittest discover -s tests -v`: **66 / 66 PASS** (64 existing + 2 new G6.1 unit tests in `tests/test_g61_ux_polish.py`).
- `python evaluation/verify_baseline.py focused`: **PASS**.

### 2. Existing Browser Regressions (Offline Chrome, 0 External API Calls)
- `evaluation/generic_browser.py`: **PASS** (`forest`, `land`, `building`, `energy`; 1440×940 and 390×844 overflow checks).
- `evaluation/g41_browser.py`: **PASS**.
- `evaluation/g42_browser.py`: **PASS** (same-snapshot preservation, unsaved guard, A→B→A→B, conflict merge, map/list pagination).
- `evaluation/g51_browser.py`: **PASS** (AOI admission, per-feature crossing, closed GPKG/CSV export).
- `evaluation/g52_browser.py`: **PASS** (AOI-aware preflight, config binding, no auto-confirmation).

### 3. G6.1 Acceptance (`evaluation/g61_browser.py`, Offline Chrome, 0 External API Calls)
- **Synthetic suite**: **PASS** (`snapshot_sha256`: `d5645ba44af52a7a87ff3bf61ff158e4bd1e8ef6e0b87a6a0c40468202d71541`, rebound SHA identical, 0 dangling GPKG pairs, 1 recomputation to AOI result).
- **Real Beijing Pilot Dataset** (CMAB 2,140 polygons `EPSG:3857` + OSM 335 polygons `EPSG:4326` + fixed 6.29 km² AOI `OGC:CRS84`, identical inputs and hashes to G6.0):
  - **Snapshot SHA-256 parity with G6.0**: `66ab1881e9c07c62c0631ab8d81cc9cf6bbf4494c5195f48539262a9cc83d65c` (**exact match**, and identical after save → reload → reopen → rebind).
  - **Spatial counts parity with G6.0**: Primary `708` in AOI (`42` crossing), Comparison `217` in AOI (`16` crossing), `124` raw/pos-area pairs, `93` threshold candidate pairs, `90` candidate components (`87` 1:1 incl. `21` weak, `2` 1:N, `1` N:1), `742` no-candidate, `832` total cases.
  - **Recomputations to AOI result**: **1** (down from 2 in G6.0).
  - **Triage review visibility**: Review controls at `y = 410..551 px` in `940 px` viewport (**0 px scroll**, down from ~1,800 px in G6.0).
  - **Summary Markdown vs Full Markdown**: **3,808 bytes (68 lines)** vs **256,992 bytes (10,785 lines)** (98.5% smaller, exact same snapshot SHA and counts, all 3 reviewed cases & notes included).
  - **GeoPackage relational closure**: Filtered export (`3` cases, `3` primary, `4` comparison, `4` pairs, `1` excluded cross-scope below-threshold pair, **`0` dangling pairs**); All export (`832` cases, `708` primary, `217` comparison, `124` pairs, **`0` dangling pairs**).
  - **Automated script timing**: ~6.5 s end-to-end automated Chromium execution (automated execution time only; not human analyst timing).
  - **External API calls**: **0**.

## Reproducible Commands

```bash
python -m unittest discover -s tests -v
python evaluation/verify_baseline.py focused
python evaluation/g61_browser.py <OUTPUT_DIR>
python evaluation/g61_browser.py <OUTPUT_DIR> --real-data <PRIMARY_GPKG> <COMPARISON_GPKG> <AOI_GEOJSON>
```
