# Research workflow P0 — reproducible delivery

## Need, differentiation and boundary

A research user needs to reproduce a result and give a collaborator enough evidence to audit it, rather than only export a map. Previously, a complete controlled-grid handoff required separately downloading project definitions, reconciliation JSON, coarse CSV, allocation JSON, validation JSON, derived source geometry, target geometry and observed CSV. Those eight downloads were already individually available. This candidate consolidates them into one locally generated ZIP, adds one manifest with provenance and a readme, and exposes the status of the existing guided workflow. No new spatial calculation or general-purpose workflow designer was built.

This is not a claim that QGIS/ArcGIS cannot perform the methods, save models or export comparable evidence. The convenience hypothesis is a narrower constrained research template that binds the same inputs, assumptions, calculations, reviewed comparison and deliverables. Human productivity or scientific accuracy advantages remain unmeasured.

The Flensburg master's thesis uses cadastral building inventory and height/floor support, candidate attribute association, aggregate age fallback, archetype heat intensities, area sensitivity, uncertainty and external comparisons. These stages are a useful roadmap; the P0 public benchmark below is **not the full thesis**, uses neither the thesis's complete stock nor measured heat demand, and does not reproduce an unpublished coauthor manuscript. Future modules require separately audited model assumptions, permissions and exact source lineage.

## User flow

Home > Research workflow: multiscale method comparison (the existing cross-scale route). The compact four-stage panel tracks input reconstruction, user-confirmed parameters, computation and bundle availability. Source and weight changes invalidate exports; saved projects require exact source rebind and re-confirmation. No automatic claim of independent validation.

Once the connected controlled experiment finishes, choose Download research bundle (.zip). The ten members are:
- project.json (the existing portable project schema, exact evidence bytes and SHA-256);
- evidence/reconciliation.json, coarse-summary.csv, allocation.json, paired-validation.json;
- derived/source-support.geojson, targets.geojson, published-observations.csv;
- manifest.json and README.txt.

Manifest records original or clipped-input checksums and receipts, explicit grid and raster definitions, stage fingerprints, balances, paired metrics and scope/limitations, Python/library versions and actual executable source-file byte fingerprints, plus per-artifact SHA-256 and length. It is not a digitally signed certificate. Runtime/checkout line-ending differences can change the code fingerprints; exact archive equality below is within the same tested environment. Raw originals are excluded; derived geometry and observation values may still be sensitive, so the interface explicitly requests review before sharing. Only computed controlled results can generate the archive; unrelated reconciliation remains unchanged.

For re-execution, extract project.json, reopen the existing restore panel, rebind exact original CSV/ZIP and native TIFF, review settings, re-confirm, rebuild and recompute. Existing individual exports and normal/expert workspaces remain available.

One bundle replaces the eight previous individual download actions (8 to 1, seven fewer). Three source-selection occasions remain in the full public ZIP case. This is measured output-action scope, not full-task time or human productivity.

## Evidence

- Same original public Flensburg 100m/1km census and OSM-based weight raster used by PRODUCT_ACCEPTANCE and UX_AUDIT_FIXES. No raw inputs, screenshot files or private data in repo.
- 300 expected fine cells, 141 published, 159 absent, 93 zero and 48 positive; fine published sum 330 vs official coarse 376, difference -46; official coarse values only reconciliation, NOT model input.
- Same-source controlled sample N=141, relative N=48; uniform vs raster-weighted MAE 2.560959 / 2.387288; RMSE 3.544756 / 3.374078; MARE 48.0564% / 54.0898%. These are conditional method-comparison errors, not independent ground truth. Weighted improves absolute error while relative error worsens.
- Windows actual Chromium tests: existing public cut-file path and original official ZIP path. ZIP selection 141/3, archive/member and cut SHA independently checked, max loopback POST 24,380 B. Archive 78,870 B on ZIP route; direct route 77,468 B. All artifact bytes match their declared hashes; real project inside archive reopened with exact source files; direct/ZIP evidence and full archive byte-identical after rebind. Negative wrong input, tampered manifest and modified config blocked. No external API or page errors in direct/browser ZIP acceptance. The empty original-file receipt lookup exposed on rebind was fixed; no change to analytics.
- Dynamic homepage EN/ZH, 1600/390, 7 cards and details, hover, keyboard/focus/reduced motion and no overflow or external calls: PASS.
- Generated evidence screenshots and ZIP are local verification outputs only; no main merge or release.

## Repeat
`python -B -m unittest discover -s tests -q`
`python -B evaluation/verify_baseline.py focused`
`python -B evaluation/research_workflow_browser.py OUT FINE_CSV COARSE_CSV WEIGHT_TIFF CHROME`
`python -B evaluation/ux_clip_browser.py OUT ORIGINAL_ZIP FINE_CSV COARSE_CSV WEIGHT_TIFF CHROME`
`python -B evaluation/ux_project_browser.py OUT EVIDENCE ORIGINAL_ZIP ORIGINAL_ZIP WEIGHT_TIFF CHROME --project PROJECT_FROM_BUNDLE --bundle BUNDLE_ZIP`
`python -B evaluation/dynamic_catalog_browser.py OUT --chromium CHROME`

## Remaining gates

Independent professional usability tests against QGIS on the same research question are still needed. P0 does not implement partial rerun DAGs, independent heat estimates, model sensitivity B0/B1/B2 or a generic end-to-end thesis reproduction. Next stage should only add audit-friendly method comparisons that have concrete demand, rather than reimplement available GIS functionality.
