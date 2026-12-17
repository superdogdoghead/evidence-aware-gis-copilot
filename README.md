# Evidence-aware GIS Copilot

[English](README.md) · [简体中文](README.zh-CN.md)

**Compare two polygon layers, inspect differences on the map and save the evidence behind each decision.**

|Workspace|What you can do|Limits|
|---|---|---|
|Stable · main|Select areas, measure distances, intersect layers, compare shares and rankings, export HTML, CSV or JSON.|Optional DeepSeek proposes plans after approval. GIS calculations run locally.|
|[Inspector preview](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/8d4cde484c6520eda30baa02ca323608acec8d84)|Pair fields, convert units, inspect overlaps, record reviews and export Markdown or exact JSON.|Generic mode has no external AI. Cross-domain testing uses synthetic data.|

## Forest inventory comparison

![Source readings and tolerance](media/forest-inspector.png)

**12 m vs 1,220 cm** gives **+0.20 m**, exactly within the inclusive tolerance. Select another plot to see why missing values or one-to-many matches block numeric comparison.

**Research limits** · Polygon and MultiPolygon only. Overlap suggests a candidate identity. Check definitions, dates and category meanings independently. The Inspector cannot certify equivalence, aggregate complex matches or infer real-world change. Keep both original files for project recovery.

<details><summary>Run the preview on Windows with Python 3.12</summary>

```powershell
git clone --branch feat/gc-inspector-generic-research-workspace-1 https://github.com/superdogdoghead/evidence-aware-gis-copilot.git gis-preview
cd gis-preview
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-generic.txt
.venv/Scripts/python.exe -B inspector_bridge.py --port 8783 --budget 0
```

[http://127.0.0.1:8783/generic](http://127.0.0.1:8783/generic) → **Explore forest example**

</details>

## A visual tour of the Inspector preview

### 1 · Open a study

Choose two polygon files or select **Explore forest example** to load the synthetic plots shown here.

![Local import and example](media/inspector/start.png)

### 2 · Check the fields before comparing

The left panel pairs `canopy_m` with `height_cm`. Check the field inventory on the right for missing observations, then confirm the units and measurement definitions.

![Field mapping and distribution](media/inspector/fields.png)

### 3 · Why do only two of four plots have a difference?

C0001 has a usable pair. C0002 lacks a measurement. C0003 overlaps two polygons in the other inventory. C0004 is the second usable pair.

| Comparable | Missing observation | One to many |
|---|---|---|
| ![C0001](media/inspector/match.png) | ![C0002](media/inspector/missing.png) | ![C0003](media/inspector/split.png) |

**Zoom to C0003.** The dashed line divides the plot in the comparison layer. The Inspector leaves the difference blank because there is no agreed aggregation rule.

<p align="center"><img src="media/inspector/map.png" width="460" alt="C0003"></p>

### 4 · Record the decision and export

Mark a plot for investigation, save the project with your notes, then download a Markdown report or the exact JSON evidence. Both exports reference the same snapshot.

![Local exports and review notes](media/inspector/delivery.png)

## Stable workbench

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

![GIS Copilot](media/architecture.svg)

A question goes through local rules or the optional DeepSeek planner, then through plan validation against the active layers and selection. Local GIS returns the result. The application stores its lineage and shares the same record across the Canvas 2D map, grounded follow-ups, and report exports. Python, GEOS, PROJ, SQLite, and JavaScript handle data and spatial execution. [Architecture diagram and module boundaries](ARCHITECTURE.md)

## Evaluation and limitations

Historical controlled DeepSeek trials cover rectangle grouping, metric distance, compound ranking, cross-CRS intersection, and grounded explanation. An authorized historical Beijing provider plan was validated and executed locally. The English screenshots use Local rules. Independent references verified the Beijing comparison and rank, and the New York group counts and top ten. The CMAB field-mapping trial found only 2 of 7 explanations fully supported by the evidence. The workbench targets bounded regional polygon workflows. [Evaluation and historical evidence](EVALUATION.md)

## Quick start

From Windows with Python 3.12 and PowerShell 7, follow the environment setup and run `Start-GIS-Copilot.ps1`. The offline mode needs no API key. Open the fictional project and reimport its two original GeoJSON inputs to restore the map overlays. [Installation, startup and sample project](QUICKSTART.md)

## Offline and optional Live AI modes

**Offline Demo** needs no key or network. Local rules plan tasks and the GIS engine computes the results. **Live AI Demo** uses an author-configured DeepSeek credential and validates the returned plan after explicit approval of the previewed request. Historical provider evaluations and the unsent English preview are documented separately. [Setup and approval](QUICKSTART.md#optional-live-ai-demo)

## Data privacy and evidence grounding

GIS calculations and report generation happen locally. Optional live planning requires review and approval of the exact request, including the question, relevant field names, types, and scope. Geometry, source records, and calculation results stay local during planning. The English Beijing request was prepared and left unapproved. [Live AI setup and approval](QUICKSTART.md#optional-live-ai-demo)

## Demo video instructions

Use the English recording guide for a three-city author walkthrough or a shareable fictional demonstration. The guide identifies the origin of each result. [Recording guide](demo/VIDEO_RECORDING_GUIDE.md)

## Licensing and attribution

Credit the City of New York for its open data, OpenStreetMap contributors for ODbL data, and the CMAB authors for their research dataset. Reuse of the exact research derivatives and captures depends on the applicable source terms and permissions. Author-controlled application code is offered under MIT. Data, visuals and reports have separate terms. This repository contains the V1.0 portfolio release. [Licensing, attribution and dependencies](LICENSING.md)
