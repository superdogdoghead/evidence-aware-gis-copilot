# Quick start

## Setup on Windows

Verified on Windows x64, Python 3.12.10, PowerShell 7 and desktop Chrome. From the directory containing `server.py`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Mode Release
```

Open [the workbench](http://127.0.0.1:8783/). Dependency setup obtains wheels. For an offline installation, install the pinned wheels from a trusted local wheelhouse using pip's `--no-index --find-links` options. Once installed, the Offline Demo works without a key or network. A different compatible Python executable can be passed as `-PythonPath`. The app uses Shapely/GEOS, pyproj/PROJ and Python's SQLite module. The supplied wheels include the runtime libraries and PROJ data.

Keep the launch terminal open and use Ctrl+C to shut down. If port 8783 is busy, choose a free local port with `-Port 8785`. Browser refresh clears the open session. Save a project before closing it.

## Offline Demo

Use **Import my own GIS data** to open a primary polygon file and then a reference polygon file. The isolated candidate includes a fictional pair and `demo/fictional-research.gis-project.json`. To replay the sample, open the project and import the two original demo GeoJSON files to rebind the saved results. Use the real Beijing GeoPackages only where they are already available and authorized. Ask: “Compare Function category distributions for intersecting and non-intersecting features against the reference layer.” Click **Plan locally → Run local calculation**. Use **Report** for HTML, CSV and JSON. **Save** stores research artifacts and local source fingerprints. After reopening, choose the original files again to restore live overlays. In the author workspace, use the three named buttons under Datasets to open Flensburg or the saved Beijing and NYC projects. Real data acquisition and input requirements are documented in the three-city guide packaged as `demo/DATA_SETUP.md` in the isolated candidate.

## Bring your own map context

1. Import an authorized regional polygon GeoJSON or GeoPackage and open **Dataset information** to see its CRS and available fields.
2. In **Map background**, choose **Import local map context**. Try `demo/fictional-map-context.geojson` with `demo/fictional-primary.geojson`. A separate context file must be a WGS 84 GeoJSON FeatureCollection using two-dimensional longitude and latitude. Supply LineString or MultiLineString with supported `highway` or `waterway` tags.
3. For an unrecognized file, optionally declare its source, license and credit under **Source and credit** before importing. A user-declared source is labeled as such. Recognized files use their recorded provenance. **Clear** removes the custom background.
4. Context is display only. The workbench clips and projects it locally and does not change the calculation or the fit extent. Changing the primary layer or reopening the project clears it. Reports retain self-contained analytical maps.

Use a 3 MiB or smaller regional extract with up to 60,000 positions and 10,000 features or lines. Do not copy data into this repository unless its source terms and the author's release scope permit it. This release's map background uses local vectors.

## Optional Live AI Demo

In a dedicated PowerShell window:

```powershell
$env:DEEPSEEK_API_KEY = Read-Host 'DeepSeek key' -MaskInput
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1 -Mode Release -Port 8785 -LiveAI
```

Use a free port and check the **Live AI Demo** status. Enter a supported planning question and choose **Review AI request**. Review the exact body, endpoint and digest. A request is dispatched only after you check consent and click **Send one request to DeepSeek**. Inspect the returned plan before running the GIS operation. The launcher enables at most one planning attempt per process. Approved payloads can include the question, selected field names and types, and scope and layer-role metadata. Geometry, raw rows, feature identifiers and coordinates from loaded datasets remain local. Keep secrets and sensitive details out of free text. Report generation and explanations remain local in this release launcher. Historical real explanations came from separate, tightly scoped evaluations.

Close the shell or remove the environment entry with `Remove-Item Env:DEEPSEEK_API_KEY` after the demo. Provider availability, model behavior and billing are external to the local app.
