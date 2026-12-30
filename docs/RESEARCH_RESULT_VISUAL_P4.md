# P4 — Results first, detail on demand

## User need

The previous linked research workflow reduced the same real Kiel task from 79 to 39 scripted actions, but the result view showed configuration inputs, long source declarations, prior single-run metrics and seal hashes alongside the actual conclusion. This is a presentation problem, not an algorithm gap.

**After a successful linked comparison** the workspace automatically scrolls to the full-width research result. Expected, published, unpublished/reported-missing and common scored counts take priority. A concise same-source/missing disclaimer remains visible. MAE differences from the uniform baseline and a zero-based comparison chart appear next to three spatial signed-error maps. All three maps use exactly the same symmetric scale (estimate minus published value; dark blue negative, light neutral zero, brown positive); hatch means not scored. Every actual slot is drawn, with native projected grid extent and grid north orientation. These are native research grid maps, not a basemap or inferred street locations. The location context option and original single-run map remain accessible.

The one existing chain ZIP button is above the visual analysis. Optional nonprobabilistic sensitivity widths retain the explicit no-probability meaning. Detailed RMSE, MARE, totals, declared sources, hashes, delivery limitations, original P0 map/individual export and restore controls remain expandable. Edit original inputs shows the exact prior controls; changing any material setting still clears the current result. No required confirmation or original source binding was removed. Editing after a completed result now requires revealing the input panel, deliberately separate from default result reading. No extra required actions in the main workflow.

The separate manual P1/P2 views also use the same presentation hierarchy: after successful computation, the setup panel is hidden by default and accessible through Edit inputs; sample cards, chart, a short scientific caveat and export buttons remain visible. Full table, ID-level rows, provenance, method definitions and scientific limits are folded but preserved. P1/P2 have stable-ID input tables, not verified geometry, so no fictitious spatial map is added.

## Real acceptance

Same public Kiel 1km scope as P3, using original official Destatis building-construction-period ZIP and two actual OSM-derived aligned weights, 100 original slots, 66 published, 34 unpublished, 27 zeros and 39 positive. All 198 estimates matched prior independent QGIS 3.40.6 computation (1e-8 tolerance), all 300 SVG map cells correspond to sealed row values (102 missing/hatch; 198 numeric). Shared error scale ±8.72004 buildings. Three MAE 1.871901 / 1.881014 / 1.954371, optional mean deterministic widths 1.138683 / 0.603503. No automatic winning-method statement or independent truth claim. Raw private thesis data not used. This is a UI-only version.

### Measured first-visible result view

Actual Chromium, same research task and anchor (top of researchChain scrolled to viewport start), before P3 and after P4 with the same desktop/mobile sizes. Count DOM text nodes whose rendered rectangles intersect the viewport and pass hit-testing; exclude hidden/closed/clipped details and SVG titles; normalize whitespace. Input field values are not counted (this understates the old input-heavy view). This is a text-density proxy, not a human task-time or satisfaction measurement. English whitespace token counts are not generalized Chinese word counts.

| Measure | P3 before | P4 after |
|---|---:|---:|
| Desktop 1600×1000 visible characters | 2,964 | 802 (−72.9%) |
| Desktop whitespace-delimited tokens | 396 | 126 (−68.2%) |
| Chinese mobile 390×844 visible characters | 668 | 276 (−58.7%) |
| Main scripted UI actions | 39 | 39 |
| Original file selections | 3 | 3 |
| Intermediate file selections | 0 | 0 |
| Workspace transitions | 0 | 0 |
| Downloads | 1 | 1 |

Previous mobile download was below first viewport; new mobile and desktop contain counts, caveat, concise conclusion, MAE chart, all three actual spatial maps and download button within the viewport. The detailed table deliberately is not in the default viewport. Desktop one-screen result no longer displays the many input fields, prior map, raw declarations or hashes; mobile no horizontal page overflow. Shared result design also verified in real P1/P2 screenshots.

### Integrity and tests

No engine Python or numerical contract changes. Result SHA b5d98b7f6f71a293c7f2fb4bb9f1420d51b54126381eca17ff0909ca19a366cb; before P3, after P4, and fresh-session rebind archives byte-identical (ZIP SHA-256 cc8066f248491cda29832475bb77ee19501ed5d34b290d8ebcb7d6606c1ea2c7). P1 public JSON and P2 public sensitivity and synthetic predictive JSON also byte-identical across versions. Changing units while retaining A disables link and export; tampered chain and range-choice mismatch rejected; explicitly no-range delivery has no interval evidence. Original P0/P1/P2 regressions and dynamic homepage browser verification pass with no external requests/page errors. 223/223 full unit tests and focused baseline pass; added real browser assertions for all chart/map values and default collapsed details without changing unit engine tests. Screenshots, viewport counts and audit output remain external verification evidence, not data committed to the repository.

Re-run: `python -B -m unittest discover -s tests -q`; `python -B evaluation/verify_baseline.py focused`; `python -B evaluation/research_chain_browser.py OUT ORIGINAL_ZIP PUBLIC_KIEL_AUDIT_DIR CHROME`; existing P0/P1/P2/dynamic catalog browser scripts. For before-view comparison use P3 exact source and the same capture measurement from the visual audit (same anchor/viewport). The result layout has no new GIS function, no real-world human usability validation, no mobile field-inspection session and no independent observed heat data; further product decisions should be guided by using the workflow with researchers.
