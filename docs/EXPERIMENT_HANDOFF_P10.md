# P10 - Experiment handoff and independent reviewer replay

Candidate from P9 48363afd5fbdc897075204b41ccdf4d42b9fc7cf. No spatial algorithm is added. The project workbench still supports polygon references and its original standalone evidence exports; this phase adds replayable **point/polygon review experiments**, not a universal modeler, a multi-user database, or a full thesis workflow.

## Research question and workflow

Can a reviewer recover which setting changed, see which stable point classifications changed, reproduce both results from the exact original bytes, and inspect each run's own notes without asking the author to reconstruct the session?

1. Add two local GeoJSON sources in Project workbench. Open Point review. Run, add an optional note, and select Record result + notes. Repeat with another declared configuration.
2. Select two saved runs with the same ordered original input fingerprints, software binding, and point roster. Compare exact changed settings, count of changed categories, category transitions and the first 100 changed stable point keys. These are descriptive differences from recorded results, not accuracy gains or significance.
3. Export handoff: one bounded JSON manifest contains source fingerprints and metadata, per-run configuration, computation fingerprint, existing nested review-project manifest and note/UI state, result categories, analysis code hashes (normalized newlines), Python/Shapely/GEOS/pyproj/PROJ versions. No raw geometry/properties/bytes are included. Names and notes may themselves contain sensitive data; inspect before sharing. Send original files separately only when authorized.
4. Fresh reviewer opens handoff, rebinds exact original files (same filename with changed bytes is refused), selects Replay & inspect for each run. Backend hashes original text bytes, checks roles and versions, reruns the existing analysis, checks audit, summaries and per-point category sequence, validates each note and selected case and restores it in the full map workspace. Merely rebinding files is not reproduction. Replay status is session-local; no claim of external authority. A new review annotation can be explicitly recorded as a separate revision, even when the computation SHA is identical. Earlier experiment and note remain unchanged.
5. Existing full evidence JSON, CSV and GeoPackage still download separately from the point workflow; the handoff does not include them verbatim. Existing P7 fingerprints remain readable but cannot replay without recorded configuration. Polygon references are intentionally not upgraded in P10.

Integrity checks detect accidental changes or inconsistent payloads; a party can deliberately re-seal changed notes. There is no digital signature, trusted author identity, independent validation or proof the original input data are correct. Software mismatch blocks exact replay rather than silently accepting a different version. The local API's 32 MiB JSON request limit still applies, including escaped original texts; the project manifest is bounded to 2 MiB, 24 runs, original limits 16 MiB per file / 12 sources / 48 MiB inventory. Browser JSON numeric normalization is explicit; unsafe large integers are refused. None of the workflows calls an external service.

## Actual browser handoff on public NYC data

102 original OSM mapped representative locations and 39 NYC municipal buildings. Raw SHA-256 point file 7d8aa8aa9e83d71262b0cc32fe119363470140bca740a34bf1b4ea31f78a0335, polygon file b58729a73bda712b3263cdc0668dcf742b9b4508434d313401c02d8bc95bd64a.

| Radius | Eligible interior | Review | No candidate | Invalid |
|---|---:|---:|---:|---:|
| 0 m | 47 | 0 | 55 | 0 |
| 25 m | 47 | 14 | 41 | 0 |

All 14 category transitions are no candidate -> review, not confirmed identity. The two notes on the same point have different meanings and are preserved independently. Saved computation hashes are 4fabae3ca3b8c2716235d783e8f084e44a98f7bb8d00f778f41df3c36e3474b6 and 8990116f042c6e0856c8a441594a1f6c9a306dcff7127a32182e045517d1c177. Both standalone P9 and author P10 evidence, then reviewer P10 exports, are byte-identical including each run's note. A third reviewer note revision retains both original records exactly. Replacing the municipal file with a same-name file plus one whitespace byte is rejected even though geometry is identical. Fresh browser receives only the handoff and separately selected files. No API beyond local loopback; no page errors.

| Reviewer actions and files | Existing P9 individual review-project restore | P10 |
|---|---:|---:|
| Saved project files selected | 2 | 1 |
| Original file-picker events | 4 | 1 (two originals selected together) |
| Verified actual computations | 2 | 2 |
| Notes separately restored | 2 | 2 |
| Recorded comparison of radius and category transitions | manual cross-run analysis | direct |
| Metadata file size | 1,651 B total (individual project files, no project overview) | 4,934 B (handoff includes inventory, software, category sequences, run records) |

This is a scripted browser operation comparison against the real existing strongest single-run P9 project restore, not human time/efficiency or faster algorithm execution. Two single-run manifests were reopened in the actual P9 point workspace, not a deliberately weak manual baseline. P9 workbench already recorded both result fingerprints, but did not store their parameters and notes.

## Mature GIS comparison

QGIS Processing History already records commands and supports reruns, and the Model Designer composes workflows; see [QGIS 3.44 processing history](https://docs.qgis.org/3.44/en/docs/training_manual/processing/log.html) and [QGIS Processing introduction](https://docs.qgis.org/testing/en/docs/user_manual/processing/intro.html). Saving parameters/re-running alone is not a differentiator.

Cross-check with the previously executed real QGIS 3.40.6 native Processing benchmark artifacts: the earlier NYC municipal GeoJSON had different raw bytes (cbf786379f42efd2143c4cbb0d11bcb4c270a6808ff68b3ef3517b4ddb11e7c6) but all 39 identical IDs in the same order and topologically equivalent geometries; the 102 point file is byte-identical. Independent comparison of the saved QGIS standardized result with P10 evidence: all 102 point IDs, candidate counts and statuses exactly match for both radii; all 47/80 candidate relation edges match, maximum distance discrepancy 2.19e-9 m. QGIS's existing benchmark writes GeoPackage, saves and reopens QGZ, and restores a note. QGIS can achieve a portable two-run handoff using a model/history, explicit original file fingerprints, review layers and a companion comparison. P10's narrow value is the integrated, constrained exact-input replay and per-run note/transition workflow. The earlier numerical cross-check does not establish a QGIS usability or efficiency advantage; the new saved-model handoff test is described below.

## Regression
- 237/237 unit tests (5 new) and frozen focused baseline.
- P7 actual project browser, P10 actual fresh-context handoff/revision and P9 real Flensburg + synthetic predictive visual browser.
- P7 exact polygon snapshot and point audit/evidence unchanged; P9 all three scenario/interval JSON and CSV pairs and actual grid chain unchanged. Research ZIP differs only because its nested manifests correctly include the changed inspector_bridge.py code checksum; the actual filename/hash and every non-manifest artifact and nested member checked, no numerical evidence changed. Prior strict comparison default remains intact.
- Responsive Chinese 390 px and desktop browser verified with no horizontal overflow; no human study.

### Additional actual QGIS two-run handoff

The follow-up headless QGIS 3.40.6 trial uses the actual saved native Processing model, not an imitation of the engine. Four model steps: join attributes by location; reproject each source to a declared local AEQD CRS; join by nearest (all 39 potential neighbours bounded by radius). Companion Python derives the exact direct/near categories, writes two independent review-note layers, and stores the original-byte hashes, radius, model SHA, runtime and actual generated Processing commands. The generated commands reference memory-layer handles, so the companion script reconstructs the inputs instead of treating those transient commands as portable.

Actual author outputs: point_review.model3 (23,548 B), review.qgz (7,253 B), reviews.gpkg (151,552 B), handoff.json (1,772 B); the authored companion script is evaluation/qgis_experiment_handoff_reference.py. This is a more capable benchmark than deliberately rerunning GIS commands from memory. Author and fresh reviewer run the model with the same exact QGIS originals. The fresh process reads only the copied four files, reopens the QGZ with both layers from the new directory, recomputes 0 m and 25 m from the separately supplied originals, verifies both standardized computation digests, and confirms both different notes. Same-name wrong-byte input is rejected by the companion SHA check. The model achieves 47/55 at 0 m and 47/14/41 at 25 m, 47 / 80 candidate edges and all 14 no-candidate-to-nearby transitions. The standardized relation/status hashes computed independently from the P10 browser evidence equal the new QGIS model hashes exactly. Standardized relation/status SHA values cd5c02b0e68dd6dfb7d626497fc30cee475983422a10d941a36a069b7c634093 and 802eecbe6025add6d2799c206256ffeca0ebe2f4dd2917bfe594b38c6d38770b.

This uses the earlier QGIS public input serialization (39 same ordered IDs and exactly topologically equivalent polygons, same point bytes as the P10 trial). The QGIS originals are exact within the two-run trial, not falsely equated byte-for-byte to P10's polygon file. The QGIS handoff can include geometry in its review GeoPackage, whereas P10's compact metadata handoff does not include full derived evidence, so file sizes are not compared as efficiency. QGIS's GUI History dialog or human performance was not tested; the model file and generated native Processing commands were actual. This benchmark demonstrates that QGIS plus a small companion script can accomplish the equivalent workflow. P10's defensible benefit is the built-in compact comparison, original-source rejection and replay/notes in a single workflow, not numerical superiority or unique capability.

Reproduce this QGIS reference on a Linux system with QGIS 3.40.6 and the two public source files (the earlier benchmark hashes above):

    QT_QPA_PLATFORM=offscreen PROJ_NETWORK=OFF /usr/bin/python3 -u evaluation/qgis_experiment_handoff_reference.py ORIGINALS AUTHOR_OUTPUT author
    # Copy handoff.json, point_review.model3, reviews.gpkg and review.qgz to a fresh REVIEWER_OUTPUT directory.
    QT_QPA_PLATFORM=offscreen PROJ_NETWORK=OFF /usr/bin/python3 -u evaluation/qgis_experiment_handoff_reference.py ORIGINALS REVIEWER_OUTPUT review

The benchmark uses hard-coded expected counts from this one public case and is not a general production workflow.
