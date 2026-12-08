# Portfolio case study

**Evidence-aware GIS Copilot** is a local spatial research workbench. Its design question was how to let a language model translate an analyst’s question into a limited GIS plan while making every number, source and uncertainty inspectable.

The implementation separates planning, validation, GIS computation and evidence. A bounded plan is checked against the active layers and spatial context before executing. The local computation freezes population memberships, values, methods and source identities. A follow-up can cite that result or derive a ranking from one saved population. The browser renders live overlays and exports a portable report without uploading geometry.

The author set the research and product direction, supplied the thesis baseline and study questions, and directed milestone scope, privacy and approval decisions. Implementation and test automation were AI-assisted. The portfolio should be presented as supervised engineering work. The author can speak directly to the decisions they made and the evidence they reviewed.

Controlled trials with CMAB and OSM included cross-CRS intersection, a compound filter and rank, metric distance, and an explanation that declined an unsupported coverage claim. The release adds an offline official-data example from Red Hook. Its 1,197 intersecting and 151 non-intersecting feature counts and derived top ten were checked against an independent reference. Both sets of evidence have a narrow, disclosed scope. The historical mapping trial showed partial explanation quality despite structurally valid evidence references.

The final V1.0 integration tested a second presentation resource independently of the analytical layers. The author approved the local-only context design. The existing Canvas renders projected road and waterway paths, with separate provenance and analysis membership. Browser and local reference checks exercise the spatial analysis beneath the presentation layer.

The workbench trades generalized natural-language coverage for reviewed operations, stable provenance and safe defaults. It is a portfolio release candidate for local research demonstrations. [Architecture](ARCHITECTURE.md) · [Evaluation](EVALUATION.md)
