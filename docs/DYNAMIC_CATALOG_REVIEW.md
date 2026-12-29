# Dynamic catalog — owner review candidate

Base: `2f750220de6ba270dd4be49f13eaa699dfcb6cf0`, original UX all-fixes branch. Only catalog markup, CSS, JS and browser test navigation/coverage are changed. No analytical method, source data, computation, evidence contract, export, public README, or previous workspace routes were modified.

## Interaction

- The default catalog shows seven short names, numbered material/geometry tags and original schematic SVG glyphs, not paragraphs. Three compact guided links are preserved; the interpretation and reproducibility notes are collapsed.
- Mouse hover lifts a card 3 CSS pixels and scales it 1.015×, within the reserved gap. Touch users simply tap. With reduced-motion enabled, transitions and transforms are disabled.
- Every tool opens an accessible native modal with the original use cases, methods, input/output, real limitations and explicit workspace link. Grid and point detail additionally retain the former guided workflow explanation and links. Clicking Close or pressing Esc returns focus to the originating card; Tab/Shift+Tab wrap inside the modal. Outside controls are inert and no link is triggered by hovering.
- Existing bilingual preference, filters, point expert link, three guided links and legacy workspace remain. No network resources or dependencies added.

## Observed verification

| Check | Result |
| --- | --- |
| 200 unit tests | PASS |
| Frozen baseline focused | PASS |
| Browser catalog and route navigation | PASS: 7 modules, 3 guided links, point expert, old generic welcome; EN/ZH desktop and 390px mobile with no overflow |
| Dynamic interactions | PASS: all seven hover scale checks without overlap or neighbor layout change; all seven detail opens/close; mobile tap; Escape/return focus; keyboard activation and Tab containment; reduced motion; filters; zero external requests and page errors |
| Optional evidence failure | PASS: full oversized official coarse CSV cannot be ignored after configuration edits; valid reselect or explicit clear only |
| Local original ZIP crop + grid experiment | PASS: 141 selected published fine cells (330 total), 159 unpublished, 3 coarse records (376 total), -46 discrepancy; verified original archive and member hashes; max loopback POST 22,780 bytes; offline map visual layer does not change calculation |
| ZIP portable project rebind | PASS: wrong and tampered files rejected, fresh browser rebind yields byte-identical result SHA-256 `601db869ba2649ca195218bad4c6121ced9ac579eb9d9569b560fdca4180cba7` |
| Raster zonal and weighted raster browser regressions | PASS: actual public Rasterio input and synthetic controls, existing routes |
| Threshold sensitivity browser regression | PASS: NYC/OSM public inputs, result rebind, stale export hiding |

The former observation validation, paired method and Flensburg strata browser scripts have route selectors updated to use the detail panel; their specific fixture collections were not available in this cloud checkout and these three scripts were not rerun here. The underlying modules and assertions remain unchanged. No Windows host deployment was verified because the computer is offline. Screenshots were captured from the actual local server in Chromium, not static mockups; output evidence and images remain outside the repository. No merge or release.

Reproduction: run `python -B -m unittest discover -s tests -q`; `python -B evaluation/verify_baseline.py focused`; `python -B evaluation/dynamic_catalog_browser.py OUT --chromium CHROME`; `python -B evaluation/catalog_browser.py OUT --chromium CHROME`. The real-input workflow scripts are documented in UX_AUDIT_FIXES.md.
