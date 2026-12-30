# Evidence-aware GIS Copilot

[English](README.md) · [简体中文](README.zh-CN.md)

## P12 candidate: start the research workspace

This independent **release-safety candidate** uses the default Inspector launcher at zero AI budget. Open the printed **http://127.0.0.1:8783/home** (or the chosen port); the root URL also opens the task catalog. Run the fictional teaching case without downloads, or prepare the exact [Flensburg frozen inputs](inspector/public-case-inputs.html) for the public same-source experiment. The historical workspace is at `/legacy` or `-Mode Release`. [Startup guide](INSPECTOR_QUICKSTART.md). The gallery and video below are the earlier documented preview preserved from main, not a recording of this candidate.

**A local-first GIS quality assurance and reproducible spatial review workspace.**

Bring two geospatial datasets, inspect their spatial relationships and attribute compatibility, review ambiguous cases on the map, then deliver results with the evidence behind them.

[Explore the current development preview](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19) · [Technical benchmark](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_REPORT.md) · [Stable V1.0 guide](QUICKSTART.md)

> **Development status:** The four review modes below are implemented and technically tested on the independent development preview (`b51b1cf`). They have not been merged into the stable `main` branch or published as a new release. No hosted public web service is provided. Professional human-user validation remains open.

[![Watch the 68-second actual GIS Copilot demonstration](media/review-preview/product-demo-cover.png)](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/main/media/review-preview/product-demo.mp4)

**[Watch the 68-second product walkthrough](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/main/media/review-preview/product-demo.mp4)** · [Open or download MP4](https://raw.githubusercontent.com/superdogdoghead/evidence-aware-gis-copilot/main/media/review-preview/product-demo.mp4) (1080p, 3.29 MB, English captions, silent). Recorded from the actual development preview with synthetic and attributed public data, not a mockup or a professional human-user study.

## Four workflows, one review loop

| Workspace | What it helps you decide | Deliverable |
| --- | --- | --- |
| [Polygon comparison](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19) · `/generic` | Which footprints overlap, which fields and units are comparable, and which one-to-many or missing cases need review? | Review, project, Markdown, CSV/JSON, GeoPackage |
| [Point-to-polygon review](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/POINT_REVIEW.md) · `/point-review` | Is a point strictly inside a polygon, on a boundary, linked to multiple possible owners, or only near a candidate within a declared radius? | Review project, candidate geometries and edges in GeoPackage, CSV/JSON |
| [Area-weighted allocation](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/AREA_ALLOCATION.md) · `/area-allocation` | How much of a nonnegative additive total is estimated to fall inside each target area? What remains outside covered space? | Project, source/target GIS layers, contribution edges, explicit residual, CSV/JSON |
| [Reviewed attribute transfer](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/ATTRIBUTE_TRANSFER_V1.md) · `/attribute-transfer` | Which source observations can support a target attribute, once semantics, spatial ownership and optional stable IDs have been checked? | Explicit decisions, independent derived GeoJSON field, CSV/JSON |

**Inspect → review → save → verify original inputs → deliver.** The current result binds to the inputs and configuration. Changing sources or analysis settings disables current delivery until recalculation. Notes and decisions can be restored by verifying the saved evidence with the original inputs; GeoPackage outputs retain stable relationship keys and audit metadata. Export options differ by mode. The English and Chinese interfaces run locally with zero external API calls in the tested review workflows.

### Workspace gallery

<details open><summary>Point-to-polygon review · public New York study</summary>

![Actual point-to-polygon review showing 102 public NYC points, 39 building polygons, and the 47 interior / 55 no-candidate result](media/review-preview/point-review.png)

*Actual development-preview interface, not a mockup. NYC OTI [building footprints](https://data.cityofnewyork.us/d/5zhs-2jue); © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. Green means a spatial candidate, not verified building identity.*

</details>

<details><summary>Polygon comparison · synthetic forest study</summary>

![Actual polygon comparison workspace with four synthetic cases and a selected overlap](media/review-preview/polygon-review.png)

*Bundled synthetic example. Inspect candidate correspondence and review exceptions before comparing attributes.*

</details>

<details><summary>Area allocation · public Census study</summary>

![Actual area allocation map showing original total, estimate, residual and conservation check](media/review-preview/area-review.png)

*U.S. Census Bureau Census 2020 TIGERweb. The visible allocated population is a uniform-area model estimate, not observed target population.*

</details>

<details><summary>Attribute transfer · synthetic conflict review</summary>

![Actual attribute transfer workspace showing a blocked conflict and recorded unresolved decision](media/review-preview/attribute-transfer.png)

*Bundled synthetic data. Conflicting source values are explicitly left unresolved, not automatically selected.*

</details>

<details><summary>Project recovery and GeoPackage delivery · verified public-data run</summary>

![Actual verified project reopen and native GIS layer download](media/review-preview/point-reopened.png)

*Public NYC OTI building footprints and © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The actual reopened project and GeoPackage delivery use the original bound inputs.*

</details>

## What the evidence shows

Two bounded public-data tasks were run with the actual Copilot browser workflow, an independent Python implementation and real QGIS 3.40.6 Processing.

- **New York point review:** 102 OpenStreetMap representative points, 39 NYC OTI building footprints. All three methods found 47 unique interior candidates; at a declared 25 m radius, all retained 80 candidate edges. Spatial candidate evidence is not verified building identity.
- **US Census area allocation:** 2 source tracts, 4 target voting districts, 7 positive-area contributions. Source total 8,415 = estimated allocation 5,683.724 + uncovered residual 2,731.276 (rounding shown). These are modeled estimates, not measured target population.
- All compared candidate/status/relationship records matched; numerical allocation differences were within predefined tolerance. Copilot also verified reopening, restored notes and selected cases, reproduced JSON/CSV and GeoPackage business tables, and rejected all six deliberate wrong-source rebinds in the benchmark.

**107 automated product tests passed** on this candidate. See the [benchmark protocol](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_PROTOCOL.md), [full report](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/a769c7d92bb1594eb1e0613ee1493d853d79068c/docs/WORKFLOW_BENCHMARK_REPORT.md), [reproduction scripts](https://github.com/superdogdoghead/evidence-aware-gis-copilot/tree/a769c7d92bb1594eb1e0613ee1493d853d79068c) and [native GIS delivery checks](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/POINT_AREA_GIS_DELIVERY.md).

This is technical consistency on fixed samples, not evidence that Copilot is faster, more accurate or more capable than QGIS or Python. QGIS Processing ran, but QGIS desktop GUI and a comparative human efficiency study were not completed. QGIS and Python can implement the same GIS operations; Copilot’s focus is a bounded, integrated review and reproducibility workflow.

## Run locally

Windows, Python 3.12 and PowerShell 7. Use a fresh project directory on a drive of your choice; choose another free local port if 8783 is occupied.

```powershell
# In your chosen project directory (for example, on D:)
git clone --branch feat/gc-inspector-point-area-gis-delivery-1 https://github.com/superdogdoghead/evidence-aware-gis-copilot.git gis-review
cd gis-review
git checkout --detach b51b1cf2fe7a846a216cd8bc520b9a8b88faec19
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-generic.txt
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Port 8783 -Budget 0
```

Once started, open one of these addresses in the browser **on your own computer**:

- [Polygon comparison](http://127.0.0.1:8783/generic) · [Point review](http://127.0.0.1:8783/point-review)
- [Area allocation](http://127.0.0.1:8783/area-allocation) · [Attribute transfer](http://127.0.0.1:8783/attribute-transfer)

Open a bundled synthetic example first. No additional input data or API key is needed for these examples once dependencies are installed. Use the language control to switch between English and Chinese. Keep the terminal running. These are loopback addresses, not online demos.

## Method and privacy boundaries

- Polygon overlap or a nearby point can be candidate evidence; it does not prove real-world identity. Missing, conflicting or incompatible attributes can remain unresolved.
- Statistical grid centroids are not observations. Allocation requires valid source polygons and a declared additive total. Uniform-area weights are a modeling assumption; uncovered residuals are preserved rather than silently redistributed.
- Attribute transfer needs independent semantic confirmation and explicit decisions. The new field does not overwrite the original data; unresolved values remain null. The [controlled same-source NYC example](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/b51b1cf2fe7a846a216cd8bc520b9a8b88faec19/docs/ATTRIBUTE_TRANSFER_V1.md) recovered 32 accepted withheld recorded years and retained 7 unresolved targets; this is not independent construction-year accuracy.
- Review workflows operate locally, with no automatic upload of geometry. Projects and exports may contain source records or notes; check their contents before sharing. Integrity hashes enable reproducibility checks, not identity or authenticity certification.

## Stable workbench and prior research

[Earlier visual guide and case numbers](https://github.com/superdogdoghead/evidence-aware-gis-copilot/blob/409fafaace09f0922d822b5f4a2915bc356499dc/README.md) (archived documentation).

The original V1.0 workbench remains on `main`. It supports bounded polygon import, spatial selection, distance, intersections, category shares, ranking, projects and HTML/CSV/JSON delivery. An optional DeepSeek planner requires approval of the exact request; deterministic GIS execution remains local.

![Earlier stable workbench using fictional example polygons](media/fictional-workbench.png)

[Stable quickstart](QUICKSTART.md) · [Architecture](ARCHITECTURE.md) · [Prior evaluation](EVALUATION.md) · [Research cases and data setup](demo/DATA_SETUP.md) · [Fictional report](demo/fictional-research-report.html)

Historical Flensburg heat demand, Beijing CMAB/OSM footprint and Red Hook flood-screening workflows retain their original scope and research data permissions. Their results should not be taken as independently validated real-world truth.

## Credits and licensing

Application code offered under MIT; data and visuals have separate terms. The public benchmark uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL 1.0), [City of New York Office of Technology and Innovation Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue), and [U.S. Census Bureau Census 2020 TIGERweb](https://www.census.gov/about/policies/citation.html). Historical CMAB research inputs must credit their authors and follow their own permissions. Raw benchmark and private research records are not bundled in the repository. [Full licensing and attribution](LICENSING.md).
