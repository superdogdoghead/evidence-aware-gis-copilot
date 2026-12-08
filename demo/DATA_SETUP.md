# Three-city demo setup

## Bring your own data

Use the bundled fictional primary layer and fictional line context to try the import workflow. For real data, use an authorized geographic extract with its source CRS and applicable credits. Local road and waterway context must use WGS 84 GeoJSON line geometry. [Quick start](../QUICKSTART.md#bring-your-own-map-context)

## Flensburg — Building Energy

In the author workspace, choose **Flensburg — Building Energy**. It opens the preserved local atlas. Switch Existing, Usual and Advanced, inspect a footprint or use **Select region** for full-building intersection statistics. The input combines the author’s thesis-derived building inventory and B0 scenario estimates. Project-specific authorization is required to obtain them. The public candidate comes with a fictional alternative.

German base mapping in the preserved atlas follows the attribution recorded in the source atlas. Reconfirm permissions for the heat data and any image made from them before sharing.

## Beijing — Spatial Data Comparison

In the author workspace, choose **Beijing — Spatial Data Comparison**. Import the original authorized CMAB and OSM project sources again to activate comparison and ranking overlays. A historical result can be read before the sources are rebound. For a fresh analysis, open a polygon layer from each authorized source in the documented format, select CMAB as primary and OSM as reference, then compare the raw `Function` values across intersecting and non-intersecting features. Counts from different extracts may differ.

- Acquire CMAB through the authoritative processed Figshare v2 release or an explicitly authorized copy. The version is catalogued as CC BY 4.0. The independent local validation used a community-mirrored Beijing subset. Rights to that exact derivative were not established for redistribution. [Paper](https://doi.org/10.1038/s41597-025-04730-5) · [Processed dataset](https://doi.org/10.6084/m9.figshare.27992417.v2)
- Acquire an extant Beijing extract from Geofabrik, apply a documented extent or building filter and export polygons with GDAL/OGR or QGIS. Retain the original OSM identifiers in separate fields. Preserve © OpenStreetMap contributors attribution and review ODbL 1.0 obligations before distributing the layer or context. The exact archived local inputs are required to restore the saved Beijing project. [Geofabrik](https://download.geofabrik.de/asia/china/beijing.html) · [OSM terms](https://www.openstreetmap.org/copyright)

## New York — Flood Exposure

From the isolated candidate root, use Python 3.12 with the application dependencies and `ogr2ogr` on PATH. The acquisition uses the city’s official endpoints and downloads bounded extracts only.

```powershell
.\.venv\Scripts\python.exe .\demo\acquire_nyc.py --out data/nyc
```

Open `nyc_buildings.gpkg` and `nyc_floodplain_2050s.gpkg`. Keep the building layer primary and choose the floodplain as reference. The companion acquisition manifest enables verified source definitions and the floodplain style. For the author’s frozen local project, choose **New York — Flood Exposure** and reimport the original GeoPackages. The isolated candidate supports creating a fresh project with a new acquisition. Upstream updates can change hashes and counts.

1. Open **Understand this dataset** and expand the official field definitions.
2. Ask “Compare GEOM_SOURCE category distributions for intersecting and non-intersecting features against the reference layer.”
3. Choose **Plan locally**, inspect the scope, then choose **Run local calculation**.
4. Read the two category shares in the comparison table. In the reviewed extract, the `Other (Manual)` share was approximately 10.74 percentage points higher among intersecting footprints. The complementary `Photogrammetric` share was lower by the same amount.
5. Ask “In the previous result, group A, rank the top 10 Photogrammetric features by highest roof_height_valid_ft.” Review and run the local plan.
6. Use **Report** to generate standalone HTML, CSV tables and JSON. Save the project separately to preserve results, citations and source bindings.

The study rectangle, in longitude/latitude, is `[-74.019, 40.671, -74.0025, 40.686]`. Footprint records intersecting the rectangle are retained in full. The 2050s scenario uses a padded area `[-74.024, 40.666, -73.9975, 40.691]`. Geometry comes from the official layers. The map uses the original urban footprints and floodplain, with a projected grid and no road or satellite basemap. Intersect counts screen contact with one mapped scenario only. [Building footprints](https://data.cityofnewyork.us/d/5zhs-2jue) · [Official fields and REST source](https://github.com/CityOfNewYork/nyc-geo-metadata/blob/main/Metadata/Metadata_BuildingFootprints.md) · [2050s floodplain](https://data.cityofnewyork.us/d/27ya-gqtm) · [NYC terms](https://data.cityofnewyork.us/stories/s/Terms-of-Use/k9k7-3cje)
