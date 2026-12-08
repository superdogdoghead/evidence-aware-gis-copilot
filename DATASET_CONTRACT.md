# Normalized GIS dataset 1.0

The bridge returns one object per selected polygon layer. The browser owns its active revision, semantic mapping table and capability report.

| Member | Meaning |
|---|---|
| `schema_version`, `id`, `revision` | Contract version, source identity derived from the exact file hash and layer name, and a session revision that increments when mappings change. |
| `name`, `layer`, `format` | File and layer identity as shown in the import panel. |
| `fields[]` | Source field name, declared SQL type where available, detected scalar, mixed, JSON or null type, missing count, duplicate count beyond the first identical scalar, unique candidate status, and numeric limits where supported. |
| `features[]` | Stable `key`, native `source_id` where present, original `attributes`, projected flat-coordinate `rings`, `bounds`, `geometry_status`, warning, and computed `area_m2` or null. Rings are closed by the renderer. The original source file is untouched. |
| `provenance` | SHA-256, source CRS and extent, CRS authority or user declaration, display and analysis CRS, projection centre, transformation method, display extent and limitations. |
| `quality` and `geometry_types` | Geometry category totals. Invalid and empty records retain their original attributes and are excluded from spatial selection and geometric area. |
| `mappings` | Table keyed by original attribute name. Each entry defines role, meaning, original and normalized units, conversion rule and factor, provenance, method, optional basis and additivity. Raw values are resolved from each feature’s attributes and normalized values are derived. |
| `capabilities[]` | Local structured entries containing a stable ID, display label, availability flag, detail, prerequisite and next action. Recalculated by `DatasetGIS.capabilities` after loading or mapping. |
| `field_declarations`, `metadata_revision` | Optional local source descriptions and declared original units, keyed by source field. Editing a declaration advances the metadata revision and invalidates prior suggestions. |
| `mappings[field].review` | M3.5B evidence for a confirmed mapping, including source field and definition, declared unit, proposal and confirmation, conversion rule, suggestion method and dataset/mapping revision. [Mapping review implementation](review.js) |

GeoJSON ordinals and GeoPackage primary keys are stable for the same source bytes and layer. A re-export or edited source is a new revision of the source identity. A user-confirmed feature or building identifier can label records while the internal key remains stable. Integers outside JavaScript’s exact range and binary attributes use tagged decimal or hexadecimal representations and are excluded from numeric statistics. Null and absent attributes are treated as missing for analysis. Zero is valid.

## Mapping and capabilities

Suggestions are based on exact, recognized field names. User confirmation provides the semantic assignment, and abbreviated fields such as `JZMJ` remain unmapped until explained. The interface supports identifier, footprint, gross floor and heated floor area, storeys, year, use, annual demand, intensity, evidence, and general numeric or categorical roles.

Supported units and conversions are defined in [dataset.js](dataset.js). Annual useful heating demand normalizes to MWh/a. Scenario totals use GWh/a in the comparison. Footprint, gross and heated area normalize to m² as distinct quantities. Intensity normalizes to kWh/(m²·a) and retains its declared denominator. An imported measured-consumption field can be inspected or mapped as a general attribute with its own meaning. The useful-demand roles exclude measured consumption, peak load and incompatible units.

Full-layer and selected-region analysis use complete feature values. Filter and rank results use their own displayed populations. A sum is available for annual useful demand or a suitable general numeric field explicitly declared additive with a definition, unit and source. Recognized identifiers, categorical values, scores, percentages and intensities are ineligible. A scenario pair needs known matching methods and the same user-declared comparison basis. Comparisons use paired records. Demand divided by positive gross or heated floor area supports intensity after the user chooses the basis. No estimates are imputed.

## Geometry and styling

The importer transforms horizontal source XY coordinates via local PROJ to a regional Lambert azimuthal equal-area CRS, centred on the geographic extent to 0.1°. Analysis and map display use the resulting metres. Polygon areas are computed in that CRS. The scale represents projected grid distance. The application rejects extents crossing the antimeridian or exceeding 30° longitude or 25° latitude. Projection uses local resources and vertex-to-vertex polygon edges. Generic numeric styles use six fixed-width bins over the active field’s full-layer extent, with separate zero and missing styles. Categorical styles order distinct values and display the first nine individually. The energy profile uses shared annual demand class limits of 10, 25, 50, 100 and 200 MWh/a.


## Local evidence review context

An exact allowlisted GeoPackage may carry mapping_evidence with a local review token and evidence package version. Arbitrary imports have no real-evidence provider entry. The existing normalized feature records and spatial operations remain local. The proposal has scope-wide, reviewed field facts only. It never includes the application feature key values, GeoPackage primary key values or original OSM identifier values.

A confirmed mapping may add evidence_pack_version and evidence_refs to mappings[field].review. These identify the facts offered for the suggestion and are retained for further local review. A user-confirmed role still passes the existing explicit mapping editor. No source values or geometries change.

