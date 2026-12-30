# P7 — unified project workbench

Independent P7 candidate from P6 58fedecaefe98e2636dd9e161661ba3d4c140e6f.

## Scope and trust boundary

A project tab keeps selected local GeoJSON File objects in browser memory. Only the exact two user-selected sources are handed to an explicitly launched, same-origin, known polygon or point workflow. Existing analysis code still reads those File objects through the local loopback APIs; this avoids repeated human file selection, not all local transfers. No IndexedDB, localStorage raw files, external API, generalized DAG, raster/GPKG project manager, or new numerical algorithms. Existing standalone formats and workflows remain available.

The source inventory verifies exact original SHA-256, byte size, geometry role, feature validity and declared/default source CRS. It does not infer a CRS, observation meaning, identity or validated truth. Input files are limited to 16 MiB each, 48 MiB total, 12 sources; unsupported/mixed/empty inputs are rejected. Only exact two-polygon inventories suggest roles in import order, and a sole point source is suggested. The user sees the choices and explicitly opens the task; an ambiguous target polygon remains unselected.

Task result references are intentionally not saved review notes or complete deliverables. The polygon API validates active owner, snapshot and both actual raw fingerprints before issuing a compact reference. The point workflow validates the current non-stale result, original source File objects and raw hashes; its own audit includes canonical source fingerprints and method settings. The parent verifies same-origin window identity, task nonce, project identity and current source bindings before accepting the reference. Starting a new polygon task invalidates the old polygon owner. Removing a source revokes its active launch references and leaves dependent recorded results historical. Opening or creating a project revokes old launches.

A manifest contains filename, metadata, source SHA, run method/result SHA and small counts. It contains no coordinates, properties or original bytes. Its checksum detects accidental edits, not malicious re-sealing or authentication. Reopening with duplicate keys or a modified checksum is rejected. Original files must be rebound by matching raw SHA; historical output references are not revalidated merely by rebinding. Download complete evidence from each analysis before closure. File names and project title are metadata and can themselves be sensitive.

## Real NYC browser test

Same original municipal polygon file reused in both standalones and project:
- Municipal polygon 39, raw SHA b58729a73bda712b3263cdc0668dcf742b9b4508434d313401c02d8bc95bd64a
- OSM polygon 58, a973cef285c9b993a7d15aa038ea5280cf5c23b49d4d5decb08231db1f86151d
- OSM locations 102, 7d8aa8aa9e83d71262b0cc32fe119363470140bca740a34bf1b4ea31f78a0335

Standalone P6 vs P7:
- Polygon 57 cases, 40 candidate pairs, 18 no-candidate cases, exact snapshot SHA 4493ae9059e23638effd1d22093aaa33779c91adf47430eae6d90938fac211de.
- Point 0 m: 47 eligible, 55 unmatched, 0 review and 0 invalid, exact audit SHA 4fabae3ca3b8c2716235d783e8f084e44a98f7bb8d00f778f41df3c36e3474b6 and evidence JSON SHA 9e539184f9ff99d25828896456f59b0666a9a85c83d556cabb13b19058a0fb7a.
- Reopened point analysis, 25 m: 47 eligible, 14 review, 41 unmatched, 0 invalid. Exact standalone/project audit SHA 8990116f042c6e0856c8a441594a1f6c9a306dcff7127a32182e045517d1c177 and byte-identical evidence. Radius proposes candidates, not verified identities.
- Two-run manifest 2,294 bytes. No raw fields or geometries. Fresh tab requires rebind; same-name changed bytes, tamper, unsupported geometry, empty and >16 MiB inputs rejected. Stale comparison cannot record, old owner rejected, unrelated tab cannot record, new project cannot receive old task references. Desktop 1280×800 and Chinese mobile 390×844: no page horizontal overflow; zero external requests or JS errors.

Scripted operation counts (excluding downloads, home navigation itself, and inspection beyond task results):
| Task | P6 standalone | P7 workbench |
|---|---:|---:|
| Initial polygon + point, file pickers | 3 | 1 |
| Total file selections (files) | 4 | 3 |
| Actions including project setup, explicit target and result recording | 11 | 10 |
| Reopened point, radius 25 m, file pickers | 1 | 0 |
| Reopened point, full task actions including record | 6 | 6 |

Not measured human time saved; an initial unoptimized four-role-selection design had 13 actions. Suggestions avoid three selections without removing explicit role review. The benefit in iterative work is reuse of originals and a coherent list of result fingerprints, not faster numerical execution.

## Regression

232 unit tests (227 prior + 5), focused baseline PASS. Actual P7 browser workflow and P6 comparative browser (polygon, threshold, point, research grid) PASS. Polygon snapshot, threshold JSON, point JSON, grid chain and all numerical evidence/CSV/derived payloads remain byte identical. The grid ZIP hash correctly differs because its nested parent manifests list changed code hashes for generic_workspace.py and inspector_bridge.py. The optional regression flag strictly compares all archive members, verifies every artifact size/hash and both actual source-code checksums, and permits only those two provenance updates. Normal strict byte comparison remains the default.

No release, main merge, public source data upload, or external provider calls.
