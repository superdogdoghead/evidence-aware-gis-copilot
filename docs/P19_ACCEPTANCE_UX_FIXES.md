# P19 · acceptance usability fixes

**Gate:** independent candidate for owner review, not production release. Based on P17 commit `f2a521d643e5adbf0f39b5a4019b5a7dbc76171b`. No new analytical methods, no source modification, no changed evidence schema or interpretation. The prior P18 independent review identified four friction points, not a new P0/P1 data error.

## What changed

- Data health summarises **currently bound sources** only. Rejected files cannot enter computation and remain individually inspectable/dismissible under a collapsed “Not imported” history. Current bound, blocked, and confirmation totals are separate; rejected filenames and full original diagnostic are retained. The action-facing Chinese explanation and common axis units are localised; technical terms and original error details remain available.
- Linked workspace reports analysis complete when the current snapshot exists, not “run the check”. Recording is disabled until a current result exists; subsequent invalidation disables recording and identifies historical results. The linked project still validates the original source references independently.
- Short desktop review (width >1100px, height ≤850px): preserve map legends, review filters, triage and next pending on screen. Move duplicate overview, guidance actions, location context and folded version settings below map; retain their controls and all data. Important qualification remains visible: cues are not errors and candidates are not verified identity.
- On successful polygon-review ZIP verification only, offer explicit **Download verified project.json**. It sends the same selected archive to the same-origin loopback endpoint for a fresh complete check, then returns the exact verified member bytes. No ZIP extraction to disk, no scripts/QGIS execution, no automatic source binding. The file selection change hides the download until verified again. Original sources and explicit rebind are still required. Other supported formats are unchanged.

## Independent browser test: before vs after

Chromium headless 158.0.8127.0, local loopback only, 1366×768 desktop, both EN and zh-CN. Use the same versioned fictional inputs (189 primary / 68 comparison polygons), deliberate invalid JSON, explicit unknown CRS and LineString. Same browser and viewport. No external requests or JS page errors on the tested routes.

| Measured outcome | P17 | P19 |
| --- | --- | --- |
| Current source summary after 3 rejected and 2 valid | 3 blocked, rejection cards visible | 2 bound, 0 blocked, 3 rejected attempts in separate collapsible history |
| Completed linked analysis status | Sources ready; run the check. | Analysis complete · record result |
| EN map element / visible pixels | 180 / 180 | 410 / 410 |
| Zh map element / visible pixels | 180 / 180 | 410 / 410 |
| Project member retrieval | Locate and extract member from ZIP manually | Click verified project download once |
| Snapshot fingerprint (both locales) | `8cc06b9ffd90faddacf561785ee9a26e7166b54bc11500b2a22fddae5cf9bd0b` | identical |

Measured visible height is the canvas intersection with the article bounding box and viewport, not screenshot size or CSS declaration. This is a controlled layout improvement, not a human-efficiency claim. Health → choose invalid batch → choose valid pair → analyse: same analytical workflow, no additional data picker. Receive ZIP → check → retrieve project member → workflow → open project → select both exact source files → rebind: on P19 the retrieval is one explicit button instead of manually searching and extracting the member. No automatic replay. 390×844 health page has no horizontal overflow; full mobile review not tested.

Actual UI verified: open rejection history then collapse, exact project bytes from valid ZIP, reject changed member and hide button, reopen project as historical until exact originals rebound, identical snapshot and review note, linked result recording and disable on config edit, previous version with controlled one-feature displacement and stable label IDs (1 changed, 188 unchanged, 0 new, 0 incomparable; historical note visible only as reference and no current decisions imported).

## Regression & limitations

- 255/255 complete unit tests; frozen focused baseline PASS (preserves corrected CIT-02, remaining frozen decisions, geometry/privacy/schema/release checks). New download unit test checks returned exact bytes, rejects standalone JSON, tampered project or other manifest member, and unsafe path.
- New end-to-end harness: `python -B evaluation/p19_acceptance_browser.py OUTPUT --chromium CHROMIUM_BINARY` (use `--baseline` against untouched P17 with the same harness). Browser observations above are from actual clicks and downloads, not inferred from source.
- Legacy `zh_review_browser.py` stops on the old expected wording “空间复核线索” versus actual dictionary “待复核线索” at line 60 on both unmodified P17 and P19. It is an existing stale assertion; not a new regression, and not claimed PASS. P19 bilingual route above separately passed. The previous P13 test is adjusted to explicitly open rejection history before checking diagnostics.
- The connected Windows checkout was unavailable. No authorised local real NYC pair/frozen Flensburg sources accessible in this checkout; public acquisition was not performed. Re-run real data and full mobile review on owner computer before release. No claims of independent scientific validity, QGIS desktop GUI re-execution, human time savings, or all-browser compatibility. P17 security restrictions still apply; static integrity does not certify trust or scientific accuracy.

Only scoped code, docs and synthetic test harness are committed. No raw real/private source data, logs, screenshots, local paths, credentials, downloaded tools or test artifacts.
