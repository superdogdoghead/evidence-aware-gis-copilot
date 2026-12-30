# P12 release-safety candidate
Independent branch, based on the P11 Flensburg case. No new GIS calculation method, no change to main or a release. The main branch's published bilingual README and media are preserved, with a candidate-specific start section.

## Polygon workspace safety
- Each tab has an isolated server-side workspace, unique opaque token and staging directory. Maximum 16, no live workspace eviction. A normal page departure attempts to release the server workspace; browser crashes may leave session directories until the local service restarts.
- Unsaved review notes/history and snapshot SHA are stored in that tab's session storage (bounded at 1 MiB); never store source geometries or files there. Draft storage is best-effort, not a durable backup. Saved project/ZIP is still the durable user-controlled record.
- Explicit recovery requires exact source rebind/recompute, including byte identity and the same configuration. A same-name altered source cannot restore notes or deliver current evidence. A copied tab cannot recover automatically. A pre-existing draft is not silently overwritten.
- Draft storage unavailable/full or conflict is visible; save a project before closing the tab.

## Entry and research case
- Inspector root and /home open the task catalog; /legacy and /index.html retain the specialized legacy workflow. Release launcher remains unchanged.
- The real Flensburg same-source experiment requires exact frozen inputs. The preparation page links to the original census archive and checks three files by size and SHA-256; it does not redistribute the private thesis or historic OSM source. An available workflow cannot guarantee access to those originals.
- The separate no-download fictional teaching case is generated locally. It uses six published sample cells (one explicit zero), 194 absent of 200 potential fine cells, and two coarse cells; fine values total 29, coarse publication total 31. It executes the same reconstruction, reconciliation, weighted allocations, paired comparison, and ZIP export rather than displaying precomputed screenshots. No real locations, observations, heat-demand values, or thesis replication are claimed.
- Paired counts label improved/unchanged/worsened absolute error relative to a declared reference, not independent accuracy; signed scenario delta instead labels lower/unchanged/higher.

## Verification
- Full units: 241/241, focused baseline PASS.
- Actual browser: root/no-data preparation and fictional run, Chinese narrow viewport, NYC 39 municipal vs 58 OSM features and distinct synthetic polygon tab simultaneously save. Both export independent project and ZIP; reload, rejected altered same-name file, exact rebind and explicit draft restore preserve A/B notes.
- Actual public Flensburg browser rejection/rebind, repeated byte-identical ZIP, exact P11 evidence chain SHA `92208ff196854346c2a658002502f654b2f76e114ab3149c398b1fc1421e5a11`. 141 same-source published cells and 159 absent; all metrics unchanged. Manifest code provenance changes are verified against actual files.
- P7 project workbench and P10 point experiment handoff actual browser regression PASS on public NYC data; 14 unmatched points become nearby review candidates, not verified building identities.
- No external requests or JS errors observed in these acceptance cases. No new professional human validation or complete thesis replay is claimed.
