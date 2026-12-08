# Architecture

```mermaid
flowchart LR
  Q["Research question"] --> P["Local rules or optional DeepSeek planner"]
  P --> V["Validate operation, fields, scope and binding"]
  V --> G["Execute GIS locally"]
  G --> R["Immutable research result and lineage"]
  R --> E["Validate and cite explanation claims"]
  R --> M["Interactive Canvas 2D map"]
  R --> X["Local HTML, CSV and JSON report exports"]
  E --> X
```

| Boundary | Implementation and trade-off |
| --- | --- |
| Local bridge and import | `server.py` binds to loopback. `ingest.py` normalizes supported polygon GeoJSON/GeoPackage layers, CRS and feature IDs. New inputs are deliberately limited to regional polygon data. |
| Planning and consent | `natural-analysis.js` handles local rules and plan review. `analysis_planner.py` emits and validates bounded DeepSeek plans when enabled. `mapping_provider.py` binds a short-lived personal approval to the exact body and local scope. Relevant field metadata and question text are the normal live planner payload. |
| Deterministic execution | `dataset.js` applies local attribute statistics, exact filtering and ranking. `distance_scope.py` calculates metric neighborhoods around a local anchor. `relationship_scope.py` projects both layers to a common local LAEA frame and checks intersections. Declared CRS and local projection assumptions matter. |
| Research evidence | `research-result.js` freezes method, source identities, group members and computed values. `research-conversation.js` validates claim types, references and direction, then renders numbers from the existing result. `research_explanation.py` supported a separate controlled aggregate evaluation. A reference can be structurally valid while supporting only part of a claim. |
| Display-only map context | `local_context.py` projects bounded WGS 84 line geometry to the active LAEA display frame. The loopback server binds each import to a current layer, and `map-view.js` draws it beneath existing analytical geometry. Its provenance labels distinguish known fingerprints from user declarations. |
| Reopening and export | `local-project.js` validates bounded project snapshots. Binding checks file fingerprints and expected layer metadata before old results can drive live overlays. `map-view.js` renders live geometry and light report snapshots through the established Canvas interface. `research-report.js` assembles portable reports locally. |

Planning and calculation are separate so a plausible model response cannot supply building counts, invent units, broaden a selection or overwrite historical numbers. A verified intersection counts distinct primary polygons that touch or overlap a reference polygon. A category share uses the valid count in its group. The result supports descriptive comparisons of the supplied layers. Entity identity, coverage, causation and statistical significance require separate evidence.

![Evidence-aware GIS Copilot architecture](media/architecture.svg)
