# Owner feedback: purpose, language consistency and guided review

**Status: independent candidate; further owner and professional GIS-user acceptance required.** Based on `c3213b294881e406297b17976d861216cd1e4790`. No merge, release, algorithm change, data interchange change or expansion of AI capabilities is included.

## What the product is for

Evidence-aware GIS Copilot is a focused local workflow for the question: can two spatial polygon datasets support the same analysis? The user examines spatial correspondence (including unresolved candidates), checks whether fields/units/definitions can be compared, records decisions, and saves sources-bound evidence plus review layers. Suitable for a bounded regional building-footprint or other polygon inventory comparison, particularly when source dates/coverage or field meanings differ. Not a general GIS editor, automatic matching service, or mechanism for establishing real-world identity, completeness or accuracy from spatial overlap.

QGIS, a custom geospatial script, or a Codex-assisted script can carry out the underlying computations. This candidate packages the steps, conditional evidence boundaries, local review records and exports. A user who already has a trustworthy one-off GIS/code workflow may not need this tool. Neither faster completion nor improved scientific accuracy nor unique GIS functionality has yet been established.

## Owner feedback addressed

- English/Chinese file chooser consistency: the actual native input is still present, accessible, keyboard-focusable and retains the old upload/cancel/reopen logic. The visible label and empty filename status are UI-localized independently of OS. The name of a chosen file is always raw; the operating system still controls the actual picker dialog. Applies to primary/comparison layers, project reopen and AOI upload.
- Welcome page: clear purpose, spatial check → attribute readiness → evidence delivery, distinct **Import my two datasets** and **Try synthetic example (no files)**. The forest example is explicitly synthetic; no real source is silently downloaded.
- Results: the map remains central; current case count, spatial review cues (not errors), no-candidate count (a subset), and recorded reviews have visible priority. The action guide responds to actual current snapshot, selection and review records. It opens existing filters/selected evidence, focuses the manual review control, opens attribute readiness, or goes to delivery. It does not create review decisions or export automatically. Detailed quality summary is collapsed initially when a case is selected; compressed caution and geometry-only status remain visible. Setup is grouped; scope & thresholds and raw technical details remain progressively disclosed. Focus map still enlarges the map on request. Historical states disable guided current-review actions.

## Second owner acceptance, 10–15 minutes

1. Open a **new independent clone** of this branch. Preserve all earlier working trees and active servers. If starting yourself, choose unused local port (e.g. 8785), use the existing Python 3.12 installation to create a clone-local `.venv`, install `requirements-generic.txt` and run `pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Port 8785 -Budget 0`. The earlier 8784 session is not replaced. Open `/generic` on the chosen port. Switch English/Chinese and check the visible file button and empty-state text (the OS dialog follows OS language).
2. Before clicking anything, explain in your own words what this tool is for and when you would use QGIS or a script instead. Try the **synthetic example** without data, then separately use two authorized real polygon layers if available. The first path is not a real-data demonstration.
3. Follow the top **Review spatial cues** action. Select a flagged case and inspect its footprints. Record one evidence-backed question or decision. Click the contextual **Check attributes** button; inspect the preparation diagnostics, which are not automatic equivalence claims. Click **Save / export evidence**. Save project and review layers and reopen/rebind original sources.
4. Return to this session or send screenshots identifying what is unclear, unhelpful, wrong, or takes too many clicks. Report whether you could decide on the next step from the first view alone. Do not use subjective confidence as proof of computed correctness.

## Verification

- Previous 64/64 unit tests, `verify_baseline.py focused`, all G3–G5.2 synthetic browser suites, and prior Chinese owner-review browser acceptance all PASS unchanged.
- New `evaluation/owner_ux_browser.py`: synthetic full flow PASS; actual NYC/OSM public source acquisition and full UI flow PASS. The test exercises real CTA/picker, direct custom label clicking and keyboard Space on native input, both translations, preserving raw filenames, cancellation after new file, existing state and note, all three workflow actions, save/reopen/rebind unchanged snapshot and filtered GIS pair closure. 390px narrow layout no horizontal overflow. All browser requests outside the local server were blocked; no LLM API requests.
- Re-acquired fixed NYC/OSM localized extent as [documented previously](OWNER_REVIEW_WORKFLOW.md): 39 valid fully-contained OTI building footprints, 41 valid fully-contained OSM building-tagged closed ways, independent brute-force Shapely reference 65 positive-area intersections and 40 candidate pairs; 39 groups and one comparison no-candidate. The same snapshot `1de9e68b3c39adc28eec1177df1702ccf61683b7f5937186b2043f6561aaeff7` was preserved through save/reopen/rebind, despite localized UI. 33 review cues are not 33 confirmed errors. Real input extracts and screenshots remain private; no raw geometry or project outputs committed.

For exact public-source acquisition and rerun:

```powershell
.\.venv\Scripts\python.exe -B evaluation\acquire_nyc_review.py --out data\nyc-review
$env:PROJ_NETWORK='OFF'
.\.venv\Scripts\python.exe -B evaluation\owner_ux_browser.py data\nyc-ux-results --real-data data\nyc-review\nyc-primary.geojson data\nyc-review\osm-reference.geojson
```

Without network, omit `--real-data` to use the synthetic fixture. `GIS_BROWSER_EXECUTABLE` may point to a compatible installed Chromium. NYC OTI data comes from [NYC Open Data Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue) and [NYC Open Data terms](https://data.cityofnewyork.us/stories/s/Terms-of-Use/k9k7-3cje). OSM data: © OpenStreetMap contributors, ODbL 1.0, [copyright and license](https://www.openstreetmap.org/copyright). Preserve these credits on any shared capture, use the public acquisition method, and do not claim broad spatial data completeness or matching accuracy.

## Benchmark proposal (NOT RUN): compare against QGIS and code

**Hypothesis to test, not a result:** a focused evidence-review workflow may reduce forgotten input/configuration/decision records or improve first-time task discoverability compared with a general GIS or newly generated code workflow. The underlying geometry calculations are not unique.

Use the exact same frozen small public source pair, geometry/CRS admission, AOI, thresholds, mapping declarations and output requirements for every tool. Save source hashes and independent intersection/overlap baseline first. A qualified GIS reviewer must define/validate what constitutes a correct review; only count a relationship as scientifically true if externally supported. Without that reviewer, check numeric evidence and explicit uncertainty statements rather than treating overlays as ground-truth identity.

Three workflows, run separately with reproducible instructions:

1. **QGIS:** import both layers; choose equivalent CRS and AOI, check geometry eligibility, compute intersections/area/IoU and apply equivalent thresholds; derive correspondence groups (can use an explicit Processing/script step); review 1:1, complex and no-candidate examples, check field definitions and save results plus project/decision log.
2. **Standalone code / Codex-assisted code:** same input and exact threshold/CRS requirements; generate or write clearly inspectable Python/GeoPandas/Shapely workflow, test results against independent reference and retain run configuration, source hashes and decision record. Allow the same assistance policy for all participants; distinguish pre-existing scripts from new ones and record model use/cost if present.
3. **GIS Copilot:** same explicit constraints and task, retain project, review note and filtered GIS export. Do not give the participant extra information that the other workflows do not receive.

Collect observed completion time including setup, task-success checklist, number and severity of wrong/unverified conclusions, source/configuration/decision completeness, re-open/reproduce success and actual cost where known; note prior GIS/coding skill and whether user learned the workflow. Use equivalent instructions, counterbalanced order or separate users and the same blinded review rubric. Compare actual numeric outputs and record unresolved errors, not just how many clicks or aesthetics. Obtain approval before recruiting 2–3 GIS users (and optional novice) for independent human acceptance. Do not claim efficiency, better accuracy, successful user validation or superiority until measured.
