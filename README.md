# Evidence-aware GIS Copilot

[English](README.md) · [简体中文](README.zh-CN.md)

Evidence-aware GIS Copilot is a local-first spatial research workbench. Its optional DeepSeek planner turns a natural-language question into a structured analysis plan. You review the exact outbound request before approving it, while geometry and source records stay on your machine. The workbench validates the plan and runs deterministic GIS calculations locally. Findings cite the saved data, method, and result. Projects and HTML, CSV, and JSON exports preserve the research for review and reproduction. Offline mode uses deterministic local planning rules.

![Actual workbench showing the fictional two-layer comparison](media/fictional-workbench.png)

*V1.0 workbench using the bundled fictional polygons and Local rules. The real-city screenshots and reports are held for local author review.*

## Technical capabilities

- Import regional polygon GeoJSON and GeoPackage layers, inspect attributes, and review field mappings.
- Select a rectangle, measure distance from a point, or intersect two layers in a common projected CRS.
- Compare original category shares, then rank numeric values within a saved comparison group.
- Trace findings to sources, eligibility rules, and immutable results. Save projects and export HTML, CSV, and JSON locally.

## Three real-world demonstrations

| Workflow | Inputs and question | Verified result and scope |
| --- | --- | --- |
| **Flensburg · Building Energy Analysis** | Residential footprints and thesis-derived annual heat-demand estimates. How do Existing, Usual, and Advanced scenarios compare? | The local atlas compares the three modelled scenarios with common colour classes and a separate missing-value category. Access to the research inputs requires permission. |
| **Beijing · Cross-source Spatial Data Analysis** | CMAB primary footprints and an OpenStreetMap reference. How do raw `Function` shares differ by intersection status? | 179 intersecting and 1,961 non-intersecting CMAB features. `Residence` is 74.86% versus 32.48%, a +42.38 percentage-point difference. The comparison describes the supplied layers. Coverage and building identity require separate evidence. |
| **New York · Urban Flood Exposure Screening** | NYC OTI Building Footprints and Future Floodplain 2050s for Red Hook. Which footprints intersect the scenario, and how do source collection methods differ? | 1,197 intersecting and 151 non-intersecting footprint records. The `Other (Manual)` share is approximately 10.74 percentage points higher in the intersecting group (24.64% versus 13.91%). The derived ranking uses positive roof heights in feet. The finding concerns polygon contact with one mapped scenario. |

[Open the fictional sample report](demo/fictional-research-report.html) · [Acquire authorized data and reproduce the workflows](demo/DATA_SETUP.md)

## Bring your own GIS data

Import a georeferenced polygon GeoJSON or GeoPackage and inspect its source CRS and attributes. Under **Map background**, import the bundled fictional context or a compatible local WGS 84 road and waterway GeoJSON. The workbench projects it into the active analytical display CRS. A local context stays with the current primary layer for the session. Existing projects and reports retain their analytical maps. [Local context walkthrough](QUICKSTART.md#bring-your-own-map-context)

## System architecture

A question goes through local rules or the optional DeepSeek planner, then through plan validation against the active layers and selection. Local GIS returns the result. The application stores its lineage and shares the same record across the Canvas 2D map, grounded follow-ups, and report exports. Python, GEOS, PROJ, SQLite, and JavaScript handle data and spatial execution. [Architecture diagram and module boundaries](ARCHITECTURE.md)

## Evaluation and limitations

Historical controlled DeepSeek trials cover rectangle grouping, metric distance, compound ranking, cross-CRS intersection, and grounded explanation. An authorized historical Beijing provider plan was validated and executed locally. The English screenshots use Local rules. Independent references verified the Beijing comparison and rank, and the New York group counts and top ten. The CMAB field-mapping trial found only 2 of 7 explanations fully supported by the evidence. The workbench targets bounded regional polygon workflows. [Evaluation and historical evidence](EVALUATION.md)

## Quick start

From Windows with Python 3.12 and PowerShell 7, run `Start-GIS-Copilot.ps1` for the Spatial Data Inspector development baseline. To open the original workbench and its fictional project, run the same launcher with `-Mode Release`. Both start offline by default. [Inspector startup](INSPECTOR_QUICKSTART.md) · [V1.0.0 workbench](QUICKSTART.md)

## Offline and optional Live AI modes

**Offline Demo** needs no key or network. Local rules plan tasks and the GIS engine computes the results. **Live AI Demo** uses an author-configured DeepSeek credential and validates the returned plan after explicit approval of the previewed request. Historical provider evaluations and the unsent English preview are documented separately. [Setup and approval](QUICKSTART.md#optional-live-ai-demo)

## Data privacy and evidence grounding

GIS calculations and report generation happen locally. Optional live planning requires review and approval of the exact request, including the question, relevant field names, types, and scope. Geometry, source records, and calculation results stay local during planning. The English Beijing request was prepared and left unapproved. [Live AI setup and approval](QUICKSTART.md#optional-live-ai-demo)

## Demo video instructions

Use the English recording guide for a three-city author walkthrough or a shareable fictional demonstration. The guide identifies the origin of each result. [Recording guide](demo/VIDEO_RECORDING_GUIDE.md)

## Licensing and attribution

Credit the City of New York for its open data, OpenStreetMap contributors for ODbL data, and the CMAB authors for their research dataset. Reuse of the exact research derivatives and captures depends on the applicable source terms and permissions. Author-controlled application code is offered under MIT. Data, visuals and reports have separate terms. This repository contains the V1.0 portfolio release. [Licensing, attribution and dependencies](LICENSING.md)
