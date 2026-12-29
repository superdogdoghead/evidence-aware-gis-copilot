# Raster zonal statistics: compare exact area fractions and pixel centres

**Independent candidate, not a release.** Parent GitHub commit: `aa9e12142c99e0e6ea5dae824b97ccb0f7a48b87`. Install `requirements-generic.txt` (includes Rasterio 1.4.4). Existing six workspaces and estimators are unchanged except navigation. Launch the normal local Inspector and select **Raster zonal stats / 栅格分区统计** (`/raster-zonal`).

## Supported operation and references

[exactextract's available operations](https://isciences.github.io/exactextract/operations.html) describe statistics weighted by pixel-coverage fraction. [Rasterio's NoData mask documentation](https://rasterio.readthedocs.io/en/stable/topics/masks.html) distinguishes GDAL validity masks and masked arrays, and discusses how a mask can override metadata NoData. These are references for the method and data model; this candidate implements its own bounded Shapely overlap and explicit conservative validity test, not the exactextract library or its optimized algorithm.

Given zone polygon P, pixel C_i, original cell value v_i, planar area A_i = area(P ∩ C_i), and pixel area A_c (constant on the admitted north-up raster), compare:

- **Intensity / continuous value:** valid-area-weighted mean sum(A_i × v_i) / sum(A_i); centre comparator mean of whole valid pixels whose centres are covered by P.
- **Integer category code:** per-class share of valid intersected area, compared with per-class share of valid included centre count. Never average class codes; class identities are retained.
- **Nonnegative additive pixel total:** sum(v_i × A_i / A_c), assuming uniform support within each original pixel; compare sum of whole valid centre-selected pixel totals. Partial-support output is only the contribution over valid overlapping pixels, not the complete zone total.

All estimators use the same band, same validity rules and original grid. The centre comparator includes points on polygon boundaries (covers predicate); neighbouring zones sharing an exact centre can independently count it, and overlapping zones are also counted independently. Do not aggregate zones to claim whole-raster conservation. Method difference is sensitivity, not measured error or statistical uncertainty.

### Admission, coverage, and metadata

- Original local GeoTIFF/BigTIFF bytes, embedded projected 2D metre CRS, unrotated north-up affine, up to 12 MiB, 4 million cells and 32 bands. No CRS inference or raster resampling. Selected real numeric non-alpha band must have scale 1, offset 0. No geographic-degree, rotated/skewed, complex, externally calibrated scale/offset or non-metre raster grids. Use an explicit upstream conversion if needed.
- Local polygon GeoJSON FeatureCollection, at most 4 MiB / 500 zones, explicit user-confirmed CRS, valid geometry and no duplicate IDs. RFC 7946 default CRS is presented for undeclared GeoJSON, not inferred from coordinate magnitude. Polygons are transformed directly to the raster CRS, retaining existing vertex segmentation; results use native projected planar m², not ellipsoidal/geodesic area, and no hidden snapping or geometry repair.
- Raster preflight returns dimensions, band data types, NoData, mask flags and CRS. User confirms band selection, data semantics, unit or category legend, and reference. No empirical meaning inferred from sample values or band name; no silently applying a scale/offset.
- Original band validity = GDAL band mask nonzero AND not equal to declared NoData (including NaN sentinel) AND finite. Overlap evidence classifies invalid area by NoData, then invalid mask, then nonfinite. Numeric zero remains valid unless excluded by these rules. Sidecars, URLs and VRT are not admitted; TIFF decoded from in-memory bytes, internal georeference only. Online PROJ and external directory scans disabled.
- Record original zone area, raster overlap, valid area, invalid area, outside-raster area and coverage fractions. Distinguish full/partial/no-valid-data/no-raster-overlap; absent statistics are null, never zero. A valid fractional overlap with no valid pixel centre still gives an area statistic and null centre statistic. Numerical area checks use a relative 1e-10 / 32 ULP tolerance for floating-point sums, not a geometry correction.
- Limits: 180,000 candidate cells and 30,000 intersection records; crop or subset larger projects. The loopback server has a 32 MiB request ceiling including nested input/evidence; reopening very large comparisons may require subsetting first. Native selected-zone preview uses at most 40×40 nearest display samples, never the statistical inputs. No fitted density, raster interpolation, land-cover legend inference or independent field validation.

### Evidence and delivery

The three-panel bilingual workspace highlights selected zone, raster and valid coverage, two methods, difference/class shares, and explicit warnings. Selection focuses the native raster preview on the zone. Export WGS84 GeoJSON with original ID, stable key, coverage/summary and hash (category distribution serialized in a property), CSV with zone/class/pixel rows, and JSON with band metadata, configuration, original zone geometry/attributes and every intersection's pixel row/column, area and fraction, centre flag, value or invalid reason. Raw original raster and zone file SHA256 plus canonical zone hash are recorded. Saved result can be reopened by restoring config for review, reconfirming, then recomputing from matching original files. Changing inputs/config invalidates exports. No cloud API request for uploaded content. Export does not include raw raster bytes; retain original TIFF and zone file to reproduce. No new GeoPackage path or automatic linkage to preceding workspaces.

## Actual verification (cloud Linux)

Run:
```sh
python -B -m unittest discover -s tests -p test_raster_zonal.py -v
python -B -m unittest discover -s tests -v
python -B evaluation/raster_zonal_browser.py <output-dir> <RGB.byte.tif> --chromium <chromium-executable>
```
For the last test acquire the original [Rasterio 1.4.4 RGB.byte.tif fixture](https://github.com/rasterio/rasterio/blob/1.4.4/tests/data/RGB.byte.tif) (see also [Rasterio reading documentation](https://rasterio.readthedocs.io/en/stable/topics/reading.html)). Browser script checks exact SHA256. The public TIFF is genuine test imagery, not calibrated field measurements; the test windows are synthetic native CRS rectangles deliberately chosen for valid and NoData-boundary coverage. Raw raster/zone geometry are not committed. Aggregate results and input hashes are in `evaluation/raster_zonal_summary.json`.

- Hand-counted 3×2 synthetic TIFF, 100 m pixels, zone area 20,800 m², valid area 16,800 m², NoData area 4,000 m². Valid coverage 80.7692%; raster overlap 100%. Values 10,20,40 intersect valid area 6,400/6,400/4,000 m²; mean 20.95238095 vs 23.33333333. With explicit pixel-total semantics on the same numeric values: 35.2 vs 70. With category semantics: area shares 38.0952%, 38.0952%, 23.8095%, vs centre shares one-third each; no category mean. Other synthetic zones with all-NoData and no raster overlap return null in both methods.
- Public 791×718 RGB TIFF, band 1 raw digital number, EPSG:32618. Two local rectangular windows, 93 positive cell overlaps. Boundary window valid coverage 89.717624%, area mean 9.3924462774 vs centre 9.3958333333. Interior window valid coverage 100%, area 97.5717948718 vs centre 93.1666666667. Independent direct rectangular-intersection arithmetic using Rasterio arrays matches each mean and coverage (1e-8 absolute / 1e-9 relative). No empirical accuracy comparison.
- **13/13 new unit tests pass; 146/147 full suite**. Sole pre-existing Linux failure: exact floating equality in `test_target_overlap_outside_source_warns_without_blocking` (100.00000000000003 versus 100); focused runner also stops on that known unit failure, not a new raster regression. Added tests cover invalid/missing/rotated CRS, explicit reprojection of polygon vertices to the native raster, masks plus declared NoData, nonfinite cells, legitimate zero, integer category and negative pixel-total gates, no centre, nulls, invalid TIFF/band, duplicate IDs and stale/tampered/recomputed evidence.
- Genuine offline Chromium: original TIFF/GeoJSON uploads, band preflight, all three semantics, raw SHA verification, GIS/CSV/JSON downloads read back, exact saved JSON reopen and wrong config block, restored configuration reconfirmed; 1600 px desktop and 390 px Chinese no horizontal overflow; zero browser JS errors and zero external requests. Six earlier mode navigation links verified, prior area/attribute/grid/ancillary synthetic browser workflows pass. Prior real NYC guided-point regression not rerun in this fresh checkout; old algorithm files unchanged.
- Windows deployment and cross-platform acceptance are separate from this cloud validation. Do not imply installed before verification.

Next: across-method sensitivity for multiple defensible supports/models and stronger dataset-specific external validation; avoid claiming method superiority from a comparison of assumptions alone.
