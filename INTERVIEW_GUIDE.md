# Interview guide

**What does the AI control?** It may propose one plan from a narrow operator set. The user reviews it. Local schema and context checks reject unsupported fields, filters and scopes before the GIS runs.

**Why use a common projected CRS?** The layer pair can arrive in different CRSs. Transforming both to a local projected frame makes the documented regional predicate reproducible. The model receives no coordinate transformations or polygon payloads.

**How did you test a trustworthy result?** Compare exact selected IDs, group counts or ranked values with an independent implementation. For Red Hook, the reference used original extracts, a brute-force predicate and EPSG:2263. The application used a local equal-area CRS and a spatial index.

**Can two footprint datasets establish missing buildings?** Geometric contact supports a descriptive partition of the imported data. Entity matching, completeness and category semantics need independent evidence. The controlled explanation explicitly declined the omission claim.

**What did live evaluation reveal?** Structured validation can ensure references exist and belong to the relevant field. Some cited explanations still made stronger claims than the evidence supported. The CMAB V2 mapping trial documented 2 of 7 fully supported explanations.

**How do reopening and approval work?** An integrity-checked project restores frozen results first. Exact source verification re-enables live overlays. A separate exact-byte approval is required for the optional provider planning request.

**What happens when the backdrop changes?** Its lines are transformed for display only. Validated plans still resolve their spatial scope from the original polygon inventory. A project can restore its analytical overlays and saved results from source fingerprints without depending on the background.

**What was your contribution?** Describe the research framing, analytical and privacy requirements, release decisions and evaluations you personally directed. Explain where AI produced code and test automation. [Case study](PORTFOLIO_CASE_STUDY.md)
