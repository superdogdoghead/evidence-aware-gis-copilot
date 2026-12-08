"""Read polygon sources without writing to uploads or resolving external resources."""

import hashlib
import json
import math
import re
import sqlite3
import struct
from collections import Counter

from pyproj import CRS, Transformer
from shapely import from_wkb, transform
from shapely.errors import GEOSException
from shapely.geometry import shape
from shapely.validation import explain_validity


MAX_FEATURES = 50000
MAX_FIELDS = 300
MAX_VERTICES = 500000
JS_SAFE_INTEGER = 2 ** 53 - 1
TYPES = {"Polygon", "MultiPolygon"}


class IngestError(ValueError):
    def __init__(self, message, code="invalid_dataset"):
        super().__init__(message)
        self.code = code


def decode(raw):
    def pairs(items):
        if len(dict(items)) != len(items):
            raise ValueError("Duplicate JSON member")
        return dict(items)

    def invalid(_):
        raise ValueError("Non-finite JSON number")

    def finite(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            return invalid(value)
        return parsed

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid, parse_float=finite)


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("PRAGMA application_id").fetchone()[0] != 0x47504B47:
        db.close()
        raise IngestError("This SQLite file is missing the GeoPackage application identifier.")
    return db


def layers(db):
    return db.execute("""
        SELECT g.table_name, g.column_name, g.geometry_type_name, g.srs_id
        FROM gpkg_geometry_columns g JOIN gpkg_contents c ON c.table_name=g.table_name
        WHERE c.data_type='features' ORDER BY g.table_name
    """).fetchall()


def inspect_file(path, extension):
    if extension == ".gpkg":
        from contextlib import closing
        with closing(connect(path)) as db:
            found = [{"name": t, "geometry": g, "supported": g.upper() in {"POLYGON", "MULTIPOLYGON", "GEOMETRY"}}
                     for t, _, g, _ in layers(db)]
        if not found:
            raise IngestError("The GeoPackage contains no registered vector feature layers.")
        return found
    doc = geojson(path)
    return [{"name": "Features", "geometry": "Polygon / MultiPolygon", "supported": True, "count": len(doc["features"])}]


def geojson(path):
    doc = decode(path.read_bytes())
    if type(doc) is not dict:
        raise IngestError("Expected a GeoJSON FeatureCollection, Feature or polygon geometry.")
    if doc.get("type") == "Feature":
        doc = {"type": "FeatureCollection", "features": [doc], "crs": doc.get("crs")}
    elif doc.get("type") in TYPES:
        doc = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": doc, "properties": {}}], "crs": doc.get("crs")}
    if doc.get("type") != "FeatureCollection" or type(doc.get("features")) is not list:
        raise IngestError("Expected a GeoJSON FeatureCollection, Feature or polygon geometry.")
    if len(doc["features"]) > MAX_FEATURES:
        raise IngestError(f"The layer exceeds the {MAX_FEATURES:,}-feature limit.")
    return doc


def validate_crs(crs):
    if not (crs.is_projected or crs.is_geographic) or len(crs.axis_info) < 2:
        raise IngestError("Provide a geographic or projected horizontal CRS.", "crs_required")
    return crs


def confirmed_crs(text):
    if not re.fullmatch(r"EPSG:[0-9]{3,8}", text, re.I):
        raise IngestError("Confirm a source CRS as an EPSG code, such as EPSG:25832.", "crs_required")
    try:
        return validate_crs(CRS.from_user_input(text))
    except Exception as error:
        raise IngestError("The supplied EPSG code is unavailable or unsuitable.", "crs_required") from error


def read_json_layer(path, override):
    doc = geojson(path)
    records = []
    for i, feature in enumerate(doc["features"]):
        if type(feature) is not dict or feature.get("type") != "Feature":
            raise IngestError(f"Entry {i + 1} is not a GeoJSON Feature.")
        attrs = feature.get("properties")
        if attrs is None:
            attrs = {}
        if type(attrs) is not dict:
            raise IngestError(f"Feature {i + 1} has invalid properties.")
        geometry = feature.get("geometry")
        if geometry is None:
            geom, issue = None, "Empty geometry"
        elif type(geometry) is not dict or geometry.get("type") not in TYPES:
            raise IngestError(f"Feature {i + 1} uses an unsupported geometry. Choose a Polygon or MultiPolygon layer.", "geometry_unsupported")
        else:
            try:
                # Shapely closes rings while reading. Detect malformed rings before calling it.
                polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
                if any(len(ring) < 4 or ring[0] != ring[-1] for polygon in polygons for ring in polygon):
                    raise ValueError("Unclosed or short ring")
                geom, issue = shape(geometry), None
            except (TypeError, ValueError, KeyError, IndexError, GEOSException):
                geom, issue = None, "Malformed geometry. Original file retained."
        records.append((str(i + 1), feature.get("id"), attrs, geom, issue))
    if override:
        return records, confirmed_crs(override), "User-confirmed EPSG code", {}
    if doc.get("crs") is not None:
        try:
            name = doc["crs"]["properties"]["name"]
            return records, validate_crs(CRS.from_user_input(name)), "Declared GeoJSON CRS (legacy extension)", {}
        except Exception:
            raise IngestError("The GeoJSON CRS declaration could not be resolved. Confirm its source CRS.", "crs_required") from None
    bounds = [g.bounds for _, _, _, g, _ in records if g is not None and not g.is_empty]
    if not bounds or any(not all(math.isfinite(x) for x in b) or b[0] < -180 or b[2] > 180 or b[1] < -90 or b[3] > 90 for b in bounds):
        raise IngestError("Coordinates cannot be confirmed as RFC 7946 longitude/latitude. Confirm the source CRS.", "crs_required")
    return records, CRS("OGC:CRS84"), "RFC 7946 longitude/latitude convention", {}


def geopackage_geom(blob, srs_id):
    if blob is None:
        return None, "Empty geometry"
    try:
        if len(blob) < 9 or blob[:2] != b"GP" or blob[2] != 0 or blob[3] & 32:
            raise ValueError("Unsupported GeoPackage binary header")
        flags = blob[3]
        if struct.unpack_from(("<" if flags & 1 else ">") + "i", blob, 4)[0] != srs_id:
            return None, "Geometry CRS differs from layer metadata"
        geom = from_wkb(blob[8 + 8 * (0, 4, 6, 6, 8)[(flags >> 1) & 7]:])
        if geom.geom_type not in TYPES:
            raise IngestError("The layer contains unsupported geometry. Choose a Polygon or MultiPolygon layer.", "geometry_unsupported")
        return geom, None
    except IngestError:
        raise
    except Exception:
        return None, "Unreadable geometry. Original file retained."


def read_gpkg_layer(path, layer, override):
    from contextlib import closing
    with closing(connect(path)) as db:
        choices = {t: (column, kind, srs) for t, column, kind, srs in layers(db)}
        if layer not in choices:
            raise IngestError("Select a registered GeoPackage layer.")
        column, kind, srs = choices[layer]
        if kind.upper() not in {"POLYGON", "MULTIPOLYGON", "GEOMETRY"}:
            raise IngestError("This layer is not polygonal. Choose a Polygon or MultiPolygon layer.", "geometry_unsupported")
        if db.execute("SELECT type FROM sqlite_master WHERE name=?", (layer,)).fetchone() != ("table",):
            raise IngestError("GeoPackage feature layers must use stored tables.")
        fields = db.execute(f"PRAGMA table_info({quote(layer)})").fetchall()
        if len(fields) > MAX_FIELDS + 1:
            raise IngestError(f"The layer exceeds the {MAX_FIELDS}-attribute limit.")
        names = [f[1] for f in fields]
        pk = [f[1] for f in fields if f[5]]
        if len(pk) != 1 or column not in names:
            raise IngestError("The layer is missing its feature key or geometry column.")
        srs_row = db.execute("SELECT organization, organization_coordsys_id, definition FROM gpkg_spatial_ref_sys WHERE srs_id=?", (srs,)).fetchone()
        if override:
            crs, method = confirmed_crs(override), "User-confirmed EPSG code"
        else:
            try:
                authority, authority_id, wkt = srs_row
                if srs in (0, -1):
                    raise ValueError("Undefined SRS")
                crs = validate_crs(CRS.from_authority(authority, authority_id) if authority.upper() == "EPSG" else CRS.from_wkt(wkt))
                method = "GeoPackage spatial reference metadata"
            except Exception:
                raise IngestError("The GeoPackage layer CRS is undefined or unavailable. Confirm its source CRS.", "crs_required") from None
        records = []
        limit = MAX_FEATURES + 1
        for row in db.execute(f"SELECT {', '.join(map(quote, names))} FROM {quote(layer)} ORDER BY {quote(pk[0])} LIMIT {limit}"):
            attrs = dict(zip(names, row))
            geom, issue = geopackage_geom(attrs.pop(column), srs)
            for name, value in attrs.items():
                if isinstance(value, bytes):
                    attrs[name] = {"binary_hex": value.hex()}
                elif isinstance(value, float) and not math.isfinite(value):
                    attrs[name] = {"non_finite": str(value)}
            records.append((str(attrs[pk[0]]), attrs[pk[0]], attrs, geom, issue))
        if len(records) > MAX_FEATURES:
            raise IngestError(f"The layer exceeds the {MAX_FEATURES:,}-feature limit.")
    return records, crs, method, {f[1]: f[2] for f in fields if f[1] != column}


def type_of(value):
    return {str: "text", int: "number", float: "number", bool: "boolean", list: "json", dict: "json"}.get(type(value), "null")


def preserve_integer(value):
    if type(value) is int and abs(value) > JS_SAFE_INTEGER:
        return {"integer_decimal": str(value)}
    if isinstance(value, dict):
        return {key: preserve_integer(item) for key, item in value.items()}
    if isinstance(value, list):
        return [preserve_integer(item) for item in value]
    return value


def display_rings(geom):
    polygons = [geom] if geom.geom_type == "Polygon" else geom.geoms
    return [[coordinate for point in list(ring.coords)[:-1] for coordinate in point[:2]]
            for polygon in polygons for ring in (polygon.exterior, *polygon.interiors) if not ring.is_empty]


def normalized(path, filename, layer, override=None, *, capture_geometry=None):
    gpkg = filename.lower().endswith(".gpkg")
    records, crs, declared_by, declared_fields = read_gpkg_layer(path, layer, override) if gpkg else read_json_layer(path, override)
    to_geographic = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True, allow_ballpark=False, only_best=True)
    geometries = [g for _, _, _, g, _ in records if g is not None and not g.is_empty]
    n_vertices = sum(len(ring) // 2 for g in geometries for ring in display_rings(g))
    if n_vertices > MAX_VERTICES:
        raise IngestError(f"The layer exceeds the {MAX_VERTICES:,}-vertex limit.")
    if geometries:
        source_extent = [fn(g.bounds[i] for g in geometries) for i, fn in enumerate([min, min, max, max])]
        lo, la, hi, ha = to_geographic.transform_bounds(*source_extent, densify_pts=21, errcheck=True)
        if (hi < lo or hi - lo > 30 or ha - la > 25 or not all(math.isfinite(x) for x in (lo, la, hi, ha))):
            raise IngestError("Use a regional layer within 30° longitude and 25° latitude that does not cross the antimeridian.", "extent_unsupported")
        center = (round((lo + hi) / 2, 1), round((la + ha) / 2, 1))
    else:
        source_extent, center = None, (0, 0)
    display = CRS.from_proj4(f"+proj=laea +lat_0={center[1]} +lon_0={center[0]} +datum=WGS84 +units=m +type=crs")
    project = Transformer.from_crs("OGC:CRS84", display, always_xy=True)

    def project_xy(x, y):
        lon, lat = to_geographic.transform(x, y, errcheck=True)
        return project.transform(lon, lat, errcheck=True)
    with path.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    identity = hashlib.sha256(f"{fingerprint}:{layer}".encode()).hexdigest()[:20]
    fields = sorted(set(declared_fields) | {k for _, _, attrs, _, _ in records for k in attrs})
    if len(fields) > MAX_FIELDS:
        raise IngestError(f"The layer exceeds the {MAX_FIELDS}-attribute limit.")
    metadata = []
    for field in fields:
        values = [preserve_integer(attrs.get(field)) for _, _, attrs, _, _ in records]
        present = [v for v in values if v is not None]
        detected = {type_of(v) for v in present}
        kind = next(iter(detected)) if len(detected) == 1 else "mixed" if detected else "null"
        scalar = kind in {"number", "text", "boolean"}
        counts = Counter(json.dumps(v, ensure_ascii=False) for v in present) if scalar else Counter()
        metadata.append({"name": field, "source_type": declared_fields.get(field), "type": kind, "missing": len(values) - len(present),
                         "duplicate_records": sum(i - 1 for i in counts.values()), "unique_candidate": bool(present) and scalar and len(counts) == len(values),
                         "range": [min(present), max(present)] if kind == "number" else None})
    features = []
    extent = None
    kinds = Counter()
    quality = Counter()
    for key, native_id, attrs, geom, issue in records:
        rings, area, bounds = [], None, None
        if geom is None or geom.is_empty:
            status = "empty" if issue in (None, "Empty geometry") else "invalid"
        else:
            kinds[geom.geom_type] += 1
            status = "valid" if geom.is_valid else "invalid"
            issue = None if status == "valid" else explain_validity(geom)
            projected = transform(geom, project_xy, interleaved=False)
            bounds = list(projected.bounds)
            if not all(math.isfinite(x) for x in bounds):
                raise IngestError("Projection failed for a feature. Check the source CRS.", "crs_required")
            rings = display_rings(projected)
            if status == "valid" and not projected.is_valid:
                status, issue = "invalid", "The projected geometry fails the topology check."
            if status == "valid":
                area = projected.area
            extent = bounds if extent is None else [min(extent[0], bounds[0]), min(extent[1], bounds[1]), max(extent[2], bounds[2]), max(extent[3], bounds[3])]
        quality[status] += 1
        feature_key = f"{identity}:{key}"
        if capture_geometry is not None:
            capture_geometry.append((feature_key, geom if status == "valid" else None))
        features.append({"key": feature_key, "source_id": preserve_integer(native_id), "attributes": preserve_integer(attrs), "rings": rings, "bounds": bounds,
                         "geometry_status": status, "warning": issue or ("Empty geometry" if status == "empty" else None), "area_m2": area})
    return {
        "schema_version": "1.0", "id": identity, "revision": 0, "name": filename, "layer": layer,
        "format": "GeoPackage" if gpkg else "GeoJSON", "fields": metadata, "features": features, "mappings": {},
        "quality": {name: quality[name] for name in ("valid", "invalid", "empty")}, "geometry_types": dict(kinds),
        "provenance": {"fingerprint_sha256": fingerprint, "source_crs": crs.to_string(), "source_extent": source_extent,
                       "crs_authority": declared_by, "display_crs": display.to_string(), "analysis_crs": display.to_string(),
                       "method": "PROJ XY transformation via CRS84 to local Lambert azimuthal equal-area (WGS 84, metres)",
                       "center_lon_lat": center, "display_extent": extent,
                       "limitations": "Regional extent only. Area uses projected polygon edges. Display/grid distances can distort away from the projection centre. Z is excluded."},
    }
