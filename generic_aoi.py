"""G5.1 explicit Common Study Area (AOI) validation, projection, and admission."""
import math
from pyproj import CRS, Transformer
from shapely import force_2d, transform
from shapely.errors import GEOSException
from shapely.geometry import box, mapping, shape
from shapely.ops import unary_union
from shapely.validation import explain_validity

import engine
from generic_foundation import digest
from ingest import TYPES, confirmed_crs, decode, validate_crs

ADMISSION_RULE = "positive_area_intersection_full_geometry"
AOI_MODES = ("polygon_geojson", "map_bbox")
MAX_AOI_BYTES = 8 * 1024 * 1024
MAX_AOI_FEATURES = 500


def _clean_coords(obj):
    if isinstance(obj, tuple):
        return [_clean_coords(x) for x in obj]
    if isinstance(obj, list):
        return [_clean_coords(x) for x in obj]
    return obj


def _geojson_geometry(geom):
    raw = mapping(geom)
    return {"type": raw["type"], "coordinates": _clean_coords(raw["coordinates"])}


def _crs_units(crs):
    unit = crs.axis_info[0].unit_name if crs.axis_info else ""
    if not unit:
        raise ValueError("AOI CRS axis units could not be determined.")
    return unit


def _validate_rings(geometry):
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    if not polygons:
        raise ValueError("AOI geometry is empty.")
    for polygon in polygons:
        if not polygon:
            raise ValueError("AOI polygon has no rings.")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("AOI polygon contains an unclosed or degenerate ring.")
            for pt in ring:
                if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                    raise ValueError("AOI coordinate must have at least X and Y.")
                if not (type(pt[0]) in (int, float) and type(pt[1]) in (int, float)
                        and math.isfinite(pt[0]) and math.isfinite(pt[1])):
                    raise ValueError("AOI contains non-finite coordinates.")


def _parse_single_geom(geometry):
    if type(geometry) is not dict or geometry.get("type") not in TYPES:
        raise ValueError("AOI must be a Polygon or MultiPolygon GeoJSON geometry.")
    _validate_rings(geometry)
    try:
        geom = force_2d(shape(geometry))
    except (TypeError, ValueError, KeyError, IndexError, GEOSException) as exc:
        raise ValueError("AOI geometry could not be parsed.") from exc
    if geom.is_empty:
        raise ValueError("AOI geometry is empty.")
    if not geom.is_valid:
        raise ValueError(f"AOI geometry is invalid ({explain_validity(geom)}). Repair it before import.")
    if geom.area <= 0:
        raise ValueError("AOI geometry has zero area.")
    return geom


def aoi_digest(crs_str, admission_rule, geometry):
    return digest({"crs": crs_str, "admission_rule": admission_rule, "geometry": geometry})


def build_aoi_config(mode, source_name, crs, crs_authority, geom):
    if mode not in AOI_MODES:
        raise ValueError("Unsupported AOI mode.")
    crs = validate_crs(crs)
    units = _crs_units(crs)
    if geom.is_empty or geom.area <= 0 or not geom.is_valid:
        raise ValueError("AOI geometry must be valid and have positive area.")
    crs_str = crs.to_string()
    geom_json = _geojson_geometry(geom)
    return {
        "mode": mode,
        "source_name": source_name,
        "crs": crs_str,
        "crs_units": units,
        "crs_authority": crs_authority,
        "admission_rule": ADMISSION_RULE,
        "geometry": geom_json,
        "sha256": aoi_digest(crs_str, ADMISSION_RULE, geom_json),
    }


def parse_aoi_geojson(raw_bytes, source_name="aoi.geojson", crs_override=""):
    if not raw_bytes or len(raw_bytes) > MAX_AOI_BYTES:
        raise ValueError("AOI GeoJSON must be non-empty and under 8 MiB.")
    try:
        doc = decode(raw_bytes)
    except Exception as exc:
        raise ValueError("AOI file is not valid JSON.") from exc
    if type(doc) is not dict:
        raise ValueError("Expected a GeoJSON FeatureCollection, Feature, or Polygon/MultiPolygon.")
    crs_decl = doc.get("crs")
    if doc.get("type") == "Feature":
        features = [doc]
    elif doc.get("type") in TYPES:
        features = [{"type": "Feature", "geometry": doc, "properties": {}}]
    elif doc.get("type") == "FeatureCollection" and isinstance(doc.get("features"), list):
        features = doc["features"]
    else:
        raise ValueError("Expected a GeoJSON FeatureCollection, Feature, or Polygon/MultiPolygon.")
    if not features:
        raise ValueError("AOI GeoJSON contains no features.")
    if len(features) > MAX_AOI_FEATURES:
        raise ValueError(f"AOI GeoJSON exceeds the {MAX_AOI_FEATURES}-feature limit.")

    geoms = []
    for idx, feat in enumerate(features):
        if type(feat) is not dict or feat.get("type") != "Feature":
            raise ValueError(f"AOI entry {idx + 1} is not a GeoJSON Feature.")
        geoms.append(_parse_single_geom(feat.get("geometry")))

    combined = geoms[0] if len(geoms) == 1 else unary_union(geoms)
    if combined.geom_type not in TYPES or combined.is_empty or not combined.is_valid or combined.area <= 0:
        raise ValueError("Combined AOI polygon is invalid or empty.")

    override = (crs_override or "").strip()
    if override:
        crs = confirmed_crs(override)
        authority = "User-confirmed EPSG code"
    elif crs_decl is not None:
        try:
            name = crs_decl["properties"]["name"]
            crs = validate_crs(CRS.from_user_input(name))
            authority = "Declared GeoJSON CRS (legacy extension)"
        except Exception as exc:
            raise ValueError("AOI CRS declaration could not be resolved. Confirm an explicit EPSG code.") from exc
    else:
        b = combined.bounds
        if not all(math.isfinite(x) for x in b) or b[0] < -180 or b[2] > 180 or b[1] < -90 or b[3] > 90:
            raise ValueError("AOI coordinates are outside RFC 7946 longitude/latitude bounds. Provide an explicit EPSG code.")
        crs = CRS("OGC:CRS84")
        authority = "RFC 7946 longitude/latitude convention"

    return build_aoi_config("polygon_geojson", str(source_name or "aoi.geojson"), crs, authority, combined)


def bbox_aoi_from_analysis(bounds, analysis_crs):
    """Convert a map-drawn rectangle [x0, y0, x1, y1] in analysis LAEA CRS to an explicit OGC:CRS84 polygon."""
    if (not isinstance(bounds, (list, tuple)) or len(bounds) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in bounds)):
        raise ValueError("Map AOI rectangle requires four finite coordinates.")
    x0, y0, x1, y1 = min(bounds[0], bounds[2]), min(bounds[1], bounds[3]), max(bounds[0], bounds[2]), max(bounds[1], bounds[3])
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        raise ValueError("Map AOI rectangle must have positive width and height.")
    rect = box(x0, y0, x1, y1)
    to_wgs = Transformer.from_crs(analysis_crs, "OGC:CRS84", always_xy=True, allow_ballpark=False, only_best=True).transform
    wgs_poly = transform(rect, to_wgs, interleaved=False)
    if not wgs_poly.is_valid or wgs_poly.is_empty or wgs_poly.area <= 0:
        raise ValueError("Map AOI rectangle could not be projected to a valid WGS84 polygon.")
    return build_aoi_config("map_bbox", "map_selection", CRS("OGC:CRS84"), "Map selection projected to OGC:CRS84", wgs_poly)


def validate_aoi_config(aoi):
    """Validate an AOI configuration object embedded in a comparison config or snapshot."""
    required = {"mode", "source_name", "crs", "crs_units", "crs_authority", "admission_rule", "geometry", "sha256"}
    if not isinstance(aoi, dict) or set(aoi) != required:
        raise ValueError("Invalid AOI configuration structure.")
    if aoi["mode"] not in AOI_MODES:
        raise ValueError("Invalid AOI mode.")
    if not isinstance(aoi["source_name"], str) or not aoi["source_name"].strip():
        raise ValueError("AOI source_name is required.")
    if aoi["admission_rule"] != ADMISSION_RULE:
        raise ValueError("Unsupported AOI admission rule.")
    try:
        crs = validate_crs(CRS.from_user_input(aoi["crs"]))
    except Exception as exc:
        raise ValueError("Invalid or unsupported AOI CRS.") from exc
    if aoi["crs_units"] != _crs_units(crs):
        raise ValueError("AOI CRS units do not match declared CRS.")
    geom = _parse_single_geom(aoi["geometry"])
    expected_sha = aoi_digest(aoi["crs"], aoi["admission_rule"], aoi["geometry"])
    if aoi["sha256"] != expected_sha:
        raise ValueError("AOI SHA-256 does not match geometry, CRS, and admission rule.")
    return geom, crs


def project_aoi(aoi, analysis_crs):
    geom, _ = validate_aoi_config(aoi)
    projected = engine.projected_polygons([("aoi", geom)], aoi["crs"], analysis_crs)
    if not projected or not projected[0][1].is_valid or projected[0][1].area <= 0:
        raise ValueError("AOI geometry could not be projected to a valid positive-area polygon in analysis CRS.")
    return projected[0][1]


def apply_aoi(geoms, aoi_geom):
    """Admit full original geometries whose intersection with aoi_geom has positive area.

    Returns (admitted_geoms, aoi_omissions, boundary_crossing) without clipping geometries.
    """
    admitted = {}
    aoi_omissions = {}
    boundary_crossing = {}
    for slot, group in geoms.items():
        kept = {}
        outside = 0
        boundary_only = 0
        crossing = set()
        for uid, geom in group.items():
            if not geom.intersects(aoi_geom):
                outside += 1
                continue
            inter_area = geom.intersection(aoi_geom).area
            if inter_area <= 0:
                boundary_only += 1
                continue
            kept[uid] = geom
            if not aoi_geom.covers(geom):
                crossing.add(uid)
        admitted[slot] = kept
        om = {}
        if outside:
            om["outside_aoi"] = outside
        if boundary_only:
            om["aoi_boundary_only"] = boundary_only
        aoi_omissions[slot] = om
        boundary_crossing[slot] = crossing
    return admitted, aoi_omissions, boundary_crossing
