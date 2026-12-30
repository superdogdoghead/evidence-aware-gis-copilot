# P11 · Flensburg public research case

This case is inspired by the building-level heat-demand research problem, **not an implementation or replication of the full thesis**. It runs the existing controlled census-grid workflow from the catalog through the comparison maps and sealed evidence export. No new spatial calculation algorithm was added.

## Run the case

1. Retain the three exact frozen files in a folder outside the tracked repository (or in ignored `runtime-tmp/`). Their names and byte hashes are in [`public_case.py`](../public_case.py). Two distinct packs are supported. Do not mix their TIFF files.
2. Optionally set `GIS_COPILOT_PUBLIC_CASE_DIR` to that folder when starting the local loopback server. This only exposes three allowlisted, byte-verified public files. It does not expose arbitrary local paths. Without the setting, select all three exact files in the case page yourself. A mismatched or same-name modified file is refused; **Start again** resets the selection.
3. Run `python -B server.py --inspector --port 8831 --budget 0`. On `/home` select the Flensburg case then **Run public experiment**. The researcher explicitly initiates the predefined analysis. The case performs the fine-grid reconstruction, clipping and official coarse reconciliation, both auxiliary weight runs, comparison, and deterministic sensitivity ranges. It uses existing result maps and evidence downloads. No online map, AI, telemetry or external request is required by the case.
4. Review the method and source declarations before reuse. Download the research ZIP from the results. It binds the original source hashes, clipping receipts, parameters and code versions, and includes nested evidence packages and derived records, not the original national ZIP, original TIFFs or OSM source XML. Retain those exact originals for replay; the hash is an integrity check, not an authenticated signature or proof of truth.

The case is a frozen experiment with one explicit run action after entry (plus file selection if not locally configured). The previous general research workflow needed separate source/mapping/clipping/setup actions and two weight runs. This is a reduced interaction sequence for one predefined case, not evidence that a scientist's total work or execution time improves; it does not replace the general workspace or the QGIS Processing model/history capabilities.

## Source packs

The common archive is `census.zip`, exact official [download](https://www.destatis.de/static/DE/zensus/gitterdaten/Gebaeude_nach_Baujahr_Jahrzehnte.zip) (22,784,397 bytes, SHA-256 `9f9f8f73f6ca68f6ff63846466f9fa0ece57dbb3e7d6af4c080aa44c98cc2283`), 2022-05-15 census, dictionary dated 2025-04-03. Attribution: Statistische Ämter des Bundes und der Länder, 2025; [Data Licence Germany attribution 2.0](https://www.govdata.de/dl-de/by-2-0). [Publication portal](https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/_publikationen.html). Class `Vor1919` counts buildings with residential space constructed before 1919; it is not heat demand or a building-level label.

The public auxiliary data are derived from two retained [OSM API area snapshots](https://api.openstreetmap.org/api/0.6/map?bbox=9.392,54.773,9.443,54.787) from 2026-12-29. © OpenStreetMap contributors; [ODbL 1.0 attribution](https://www.openstreetmap.org/copyright). They are modern mapped footprint proxies, not an exhaustive 2022 residential inventory. Unknown/other tags are excluded, not inferred nonresidential. The source XML contains contributor metadata and is not included in the repository or exported case bundle. A new live query is not guaranteed to match a retained snapshot.

- `dec29-residential`: prior 2026-12-29 public benchmark; residential, apartments, house, detached, semidetached_house, terrace, bungalow, dormitory. Source XML SHA `197297bab7281fcda3c525a1a6645099c5a33c6d7ae5ca575c542085ccbb3e43`. Uses the retained previous benchmark raster and its square-root transform (2,768 bytes each). This pack's hash identity was checked locally; the final browser acceptance below used the next pack.
- `dec29-expanded-residential`: a separate retained snapshot and explicit expanded tag set (also farm, cabin, static_caravan); XML SHA `0e462b1fe04ec95f8e7689f6f651adce0880c625d1fba214cffc6538fdcee336`. 1,084 valid mapped footprints intersect the declared scope, with exact union areas per 100 m pixel. Raster and square root (1,568 bytes each) have separately frozen SHA-256 in `public_case.py`. The cloud acceptance used this exact pack. Rebuilding both TIFFs from retained raw public input was verified byte-for-byte on the recorded software versions.

To rebuild the expanded pack with locally retained exact inputs, run:

```sh
python -B evaluation/prepare_public_flensburg.py /path/to/census.zip /path/to/flensburg.osm /new/output/folder
```

This produces only two derived TIFFs and a copy of the already-public ZIP in a new directory. It does not fetch files, publish data, or copy raw OSM records. The exact OSM bytes are needed to reproduce this frozen case; if encoding, library version, geometry or source data changes, the hash can change. If exact originals are unavailable, select fresh data and use the standard research workflow as a new experiment instead. Do not relabel an unverified recreation as the frozen run.

## Scope and scientific interpretation

Three adjacent EPSG:3035 1 km cells in a 3 km × 1 km scope (100 m = 300 possible fine slots). The controlled coarse model input is formed only from the sum and union of published fine observations; official coarse values enter solely as a reconciliation comparator. Published zeros and unpublished/absent slots remain distinct. The uniform baseline, OSM footprint density, square-root density are compared on the identical published support. Weight transformation is not fitted to the fine target counts. Deterministic sensitivity range denotes min/max of methods, never a confidence or prediction interval. The results are **same-source** error diagnostics and not independent validation, not a reconstruction of omitted cells, and not measured heating demand.

## Relationship to the thesis workflow

| Research stage | Case status | Boundary |
|---|---|---|
| ALKIS/main stock + LoD1 height/GFA proxy, ETHOS point relationships, attribute alternatives | Partial illustration | Public OSM footprint proxy only. Actual inventory, ownership and attributes are not reconstructed here. Use separate generic point/polygon and transfer workspaces as appropriate with original data. |
| Zensus spatial support | Executable controlled analogue | Same-source fine-to-coarse redistribution and method comparison. The original thesis uses construction-period inference/fallback under its own rules. |
| B0 deterministic TABULA intensity × model area; B1 area-denominator sensitivity | Not executed | Needs actual building-specific evidence, TABULA lookup/version and model assumptions, not an invented number. B1 is not observed heat. |
| B2 distributional attribute propagation (independent and 500 m shared-rank sensitivity) | Partial tooling only | Case's deterministic comparison is **not** B2 Monte Carlo. Generic interval diagnostics can compare correctly declared externally calculated distributions; this case does not generate a calibrated heat-demand distribution. |
| Validation and network/system boundaries | Not executed | No independent building-level heat observations in the public case. Restricted supplier records and thesis materials are not distributed. |

## Acceptance on the expanded pack (actual browser)

- Existing manual P10 workflow and P11 one-action case: exact same chain/evidence semantics and data. Three P11 exports (same run twice plus a fresh session with manually selected originals) match byte-for-byte. The existing nested evidence ZIP differs from P10 solely because the bridge code hash and dependent parent archive checksums correctly change; calculation data stay unchanged.
- 300 expected, 141 published (93 zero, 48 positive), 159 unpublished, 0 reported-missing. Fine sum 330; official coarse sum 376; difference −46 is a publication reconciliation, not predictor error. All methods conserve 330 over the published support.
- Uniform MAE 2.560959, RMSE 3.544756, positive-reference MARE 48.0564%; weight A 2.387288, 3.374078, 54.0898%; weight B 2.410620, 3.383719, 48.6484%. Weight A improves absolute error on 66 IDs, ties on 13, worsens it on 62. No global optimum claimed. Each map is linked to the identical slot; unavailable estimates don't appear as zero.
- Chain SHA-256 `92208ff196854346c2a658002502f654b2f76e114ab3149c398b1fc1421e5a11`; P11 repeat ZIP SHA-256 `45f1b14198a90cb7262a9abc8b8e2d9ed6f3bd814ddeee4cd63e25c856928e19`.
- Same-name changed file is refused before computation; mixed pack and directory escape unit tests pass. No raw national ZIP, OSM XML or original TIFFs are present in tracked files or generated research archive. No external API or JS error observed.
- Independent arithmetic checker `evaluation/flensburg_independent_reference.py` scanned the original archive and read native TIFFs without using the Copilot calculation engine; all 423 estimates (141 × 3), all three metrics, conservation and 159 absent slots matched.
- 239 unit tests, focused frozen verification, and original seven-card bilingual desktop/mobile catalog checks passed. The full actual one-action case, rendered Chinese/mobile view and original P10 manual flow were exercised in Chromium. QGIS GUI not part of this test; earlier P10 QGIS handoff and independent numeric comparisons remain separate evidence.
- Windows disconnected after the original local preparation. The final candidate was tested in the cloud; the final Windows preview is not confirmed. No claim that the entire private thesis was re-run.
