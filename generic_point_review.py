"""Local-only point→polygon relation audit, not an attribute transfer or allocation."""
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math

from pyproj import CRS, Geod, Transformer
from pyproj.exceptions import ProjError
from shapely import force_2d, normalize, to_wkb, transform
from shapely.errors import GEOSException
from shapely.geometry import shape, mapping
from shapely.strtree import STRtree

SCHEMA = "point-polygon-audit/1"
WGS84 = CRS.from_epsg(4326)
MAX_FEATURES = 50_000
MAX_EDGES = 250_000
MAX_RADIUS_M = 50_000
MAX_EXTENT_RADIUS_M = 150_000
PRECISION_NOTICE_M = .01
STATES = ("interior_unique", "boundary_unique", "multiple_candidates",
          "nearest_candidate", "no_candidate", "invalid")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _crs(collection, explicit):
    declared = collection.get("crs")
    legacy = None
    if "crs" in collection and declared is None and not (isinstance(explicit, str) and explicit.strip()):
        raise ValueError("GeoJSON declares null CRS; provide an explicit verified CRS")
    if declared is not None:
        if not isinstance(declared, dict) or declared.get("type") != "name" or not isinstance(declared.get("properties"), dict):
            raise ValueError("Unrecognized GeoJSON CRS declaration; convert to known CRS or remove only after verifying coordinates")
        legacy = declared["properties"].get("name")
        if not isinstance(legacy, str) or not legacy.strip():
            raise ValueError("Missing GeoJSON CRS name")
    try:
        user = CRS.from_user_input(explicit.strip()) if isinstance(explicit, str) and explicit.strip() else None
        if explicit is not None and not isinstance(explicit, str):
            raise ValueError("CRS must be a text identifier")
        declared_crs = CRS.from_user_input(legacy) if legacy else None
        if user and declared_crs and not user.equals(declared_crs, ignore_axis_order=True):
            raise ValueError("Explicit CRS conflicts with GeoJSON CRS declaration")
        crs = user or declared_crs or WGS84
    except ProjError as exc:
        raise ValueError("Invalid CRS identifier") from exc
    if not (crs.is_projected or crs.is_geographic) or len(crs.axis_info) != 2:
        raise ValueError("Use a two-dimensional geographic or projected CRS")
    return crs, "explicit" if user else "legacy_declaration" if declared_crs else "geojson_wgs84_default"


def _collection(value, label):
    if not isinstance(value, dict) or value.get("type") != "FeatureCollection" or not isinstance(value.get("features"), list):
        raise ValueError(f"{label}: expected a GeoJSON FeatureCollection")
    if len(value["features"]) > MAX_FEATURES:
        raise ValueError(f"{label}: too many features; subset to a local study area first (limit {MAX_FEATURES})")
    try:
        _json(value)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"{label}: invalid JSON values (NaN/Infinity not supported)") from exc
    return value


def _converter(source, target):
    if source.equals(target, ignore_axis_order=True):
        return lambda obj: obj
    try:
        transformer = Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False)
    except ProjError as exc:
        raise ValueError("No local coordinate transformation available") from exc
    return lambda obj: transform(obj, lambda x, y: transformer.transform(x, y, errcheck=True), interleaved=False)


def _bounds_finite(geom):
    return not geom.is_empty and all(math.isfinite(x) for x in geom.bounds)


def _valid_wgs(geom):
    if not _bounds_finite(geom):
        return False
    xmin, ymin, xmax, ymax = geom.bounds
    return -180 <= xmin <= xmax <= 180 and -90 <= ymin <= ymax <= 90 and geom.is_valid


def _number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False

def _coordinate_reason(raw):
    """Reject nonnumeric positions and unclosed rings before Shapely can repair them."""
    coordinates = raw.get("coordinates")
    def sequence(value):
        return isinstance(value, (list, tuple))
    def position(value):
        return sequence(value) and len(value) in (2, 3) and all(
            _number(v) for v in value)
    def ring(value):
        return sequence(value) and len(value) >= 4 and all(position(v) for v in value) and value[0] == value[-1]
    def polygon(value):
        return sequence(value) and bool(value) and all(ring(v) for v in value)
    if coordinates is None or coordinates == [] or coordinates == ():
        return "empty_geometry"
    if raw["type"] == "Point":
        return None if position(coordinates) else "invalid_coordinate_structure"
    if raw["type"] == "Polygon":
        return None if polygon(coordinates) else "invalid_polygon_rings"
    return None if sequence(coordinates) and all(polygon(v) for v in coordinates) else "invalid_polygon_rings"

def _features(collection, role, crs):
    to_wgs = _converter(crs, WGS84)
    rows = []
    native = {}
    wgs = {}
    ids = defaultdict(list)
    geometries = defaultdict(list)
    wanted = {"Point"} if role == "point" else {"Polygon", "MultiPolygon"}
    for i, feature in enumerate(collection["features"], 1):
        key = f"{role}-{i:06d}"
        obj = feature if isinstance(feature, dict) else {}
        raw = obj.get("geometry")
        source_id = obj.get("id")
        props = obj.get("properties")
        row = {f"{role}_key": key, "source_id": source_id, "source_geometry": raw,
               "properties": props, "geometry": None, "status": "invalid", "invalid_reason": None,
               "duplicate_id": False, "duplicate_geometry": False}
        if role == "point":
            row["point"] = None  # alias for display compatibility
            row["candidates"] = []
            row["candidate_count"] = 0
            row["nearest_distance_m"] = None
            row["precision_notice"] = False
        rows.append(row)
        if source_id is not None:
            ids[_json(source_id)].append(row)
        reason = None
        if obj.get("type") != "Feature":
            reason = "not_feature"
        elif not isinstance(props, (dict, type(None))):
            reason = "invalid_properties"
        elif source_id is not None and (isinstance(source_id, bool) or not isinstance(source_id, (str, int, float))):
            reason = "invalid_id"
        elif raw is None:
            reason = "empty_geometry"
        elif not isinstance(raw, dict) or raw.get("type") not in wanted:
            reason = "unsupported_geometry_type"
        elif (coordinate_reason := _coordinate_reason(raw)) is not None:
            reason = coordinate_reason
        else:
            try:
                geom = force_2d(shape(raw))
                if geom.is_empty:
                    reason = "empty_geometry"
                elif not _bounds_finite(geom) or not geom.is_valid:
                    reason = "invalid_geometry"
                else:
                    geographic = to_wgs(geom)
                    if not _valid_wgs(geographic):
                        reason = "invalid_geographic_geometry"
                    else:
                        row["geometry"] = mapping(geographic)
                        if role == "point":
                            row["point"] = row["geometry"]
                        row["status"] = "valid"
                        native[key] = geom
                        wgs[key] = geographic
                        geometries[to_wkb(normalize(geom))].append(row)
            except (TypeError, ValueError, KeyError, IndexError, OverflowError, GEOSException, ProjError):
                reason = "invalid_geometry_or_transform"
        row["invalid_reason"] = reason
    for group in ids.values():
        if len(group) > 1:
            for row in group:
                row["duplicate_id"] = True
    for group in geometries.values():
        if len(group) > 1:
            for row in group:
                row["duplicate_geometry"] = True
    return rows, native, wgs


def _local_crs(geometries):
    if not geometries:
        return None, None
    bounds = [g.bounds for g in geometries]
    xmin, ymin = min(b[0] for b in bounds), min(b[1] for b in bounds)
    xmax, ymax = max(b[2] for b in bounds), max(b[3] for b in bounds)
    lon, lat = (xmin + xmax) / 2, (ymin + ymax) / 2
    if xmax - xmin > 180 or ymin < -85 or ymax > 85:
        raise ValueError("Extent crosses the antimeridian or exceeds supported latitude ±85°; partition to local study areas")
    geod = Geod(ellps="WGS84")
    distances = [geod.inv(lon, lat, x, y)[2] for x in (xmin, xmax) for y in (ymin, ymax)]
    if max(distances) > MAX_EXTENT_RADIUS_M:
        raise ValueError("Study extent exceeds 150 km from its bounding-box centre; partition into local study areas")
    crs = CRS.from_proj4(f"+proj=aeqd +lat_0={lat:.12f} +lon_0={lon:.12f} +datum=WGS84 +units=m +no_defs +type=crs")
    return crs, [xmin, ymin, xmax, ymax]


def analyze_points(point_collection, polygon_collection, point_crs=None, polygon_crs=None,
                   radius_m=0, point_semantics="observation"):
    """Return reproducible evidence, preserving raw GeoJSON data and all ambiguous candidates.

    Cover predicates are evaluated in the polygon's original CRS (points transformed only
    when necessary). If no polygon covers a point, list every polygon at <= explicit
    search radius, ordered by approximate local projected distance. No assignments occur.
    Grid/statistical centroids require area-support allocation and are refused.
    """
    if point_semantics not in ("observation", "representative"):
        raise ValueError("Only observation or representative point semantics supported; statistical grid centroids require area-support allocation")
    if not _number(radius_m) or not 0 <= radius_m <= MAX_RADIUS_M:
        raise ValueError("Search radius must be 0–50,000 metres (0 disables nearest candidates)")
    pc = _collection(point_collection, "Points")
    gc = _collection(polygon_collection, "Polygons")
    pcrs, p_origin = _crs(pc, point_crs)
    gcrs, g_origin = _crs(gc, polygon_crs)
    cases, pn, pw = _features(pc, "point", pcrs)
    polygons, gn, gw = _features(gc, "polygon", gcrs)
    local, bounds = _local_crs(list(pw.values()) + list(gw.values()))
    target = _converter(WGS84, local) if local else None
    into_polygon = _converter(pcrs, gcrs)
    # Distances and topology are intentionally separate. The metric geometry is
    # an approximation to reprojected line segments; topology uses native polygons.
    gkeys = list(gn)
    gp, validkeys = [], []
    if target:
        for key in gkeys:
            try:
                metric = target(gw[key])
                if not _bounds_finite(metric) or not metric.is_valid:
                    raise ValueError("invalid metric geometry")
                gp.append(metric)
                validkeys.append(key)
            except (ValueError, GEOSException, ProjError):
                row = polygons[int(key.rsplit("-", 1)[1]) - 1]
                row.update(status="invalid", invalid_reason="invalid_metric_geometry", geometry=None)
    gkeys = validkeys
    native_tree = STRtree([gn[key] for key in gkeys])
    metric_tree = STRtree(gp)
    polygon_rows = {row["polygon_key"]: row for row in polygons}
    counts = Counter()
    edge_count = 0
    cross_crs = not pcrs.equals(gcrs, ignore_axis_order=True)
    coverage_by_polygon = Counter()
    nearest_by_polygon = Counter()
    polygon_category_keys = defaultdict(lambda: defaultdict(list))
    for row in cases:
        if row["status"] == "invalid":
            counts["invalid"] += 1
            continue
        key = row["point_key"]
        try:
            native_point = into_polygon(pn[key])
            metric_point = target(pw[key])
            if not _bounds_finite(native_point) or not _bounds_finite(metric_point):
                raise ValueError("invalid transformed point")
        except (ValueError, ProjError, GEOSException):
            row.update(status="invalid", invalid_reason="invalid_metric_or_native_transform", geometry=None, point=None)
            counts["invalid"] += 1
            continue
        candidates = []
        for index in native_tree.query(native_point):
            i = int(index)
            polygon = gn[gkeys[i]]
            if polygon.covers(native_point):
                kind = "interior" if polygon.contains(native_point) else "boundary"
                candidates.append((i, kind, 0.0))
        if cross_crs and gkeys:
            # Report proximity to a polygon boundary as a diagnostic only; never
            # silently buffer/snapping an ambiguous transformed point into a match.
            row["precision_notice"] = any(gp[int(i)].boundary.distance(metric_point) <= PRECISION_NOTICE_M
                                            for i in metric_tree.query(metric_point, predicate="dwithin", distance=PRECISION_NOTICE_M))
        if candidates:
            status = "multiple_candidates" if len(candidates) > 1 else candidates[0][1] + "_unique"
        else:
            if radius_m > 0:
                for index in metric_tree.query(metric_point, predicate="dwithin", distance=radius_m):
                    i = int(index)
                    dist = float(gp[i].distance(metric_point))
                    if dist <= radius_m:
                        candidates.append((i, "within_radius", dist))
            status = "nearest_candidate" if candidates else "no_candidate"
        candidates.sort(key=lambda t: (t[2], gkeys[t[0]]))
        edge_count += len(candidates)
        if edge_count > MAX_EDGES:
            raise ValueError("Candidate edge limit exceeded; subset data or reduce radius before analysis")
        for i, relation, distance in candidates:
            pk = gkeys[i]
            source = polygon_rows[pk]
            row["candidates"].append({"polygon_key": pk, "source_id": source["source_id"],
                                      "relation": relation, "distance_m": distance})
            (nearest_by_polygon if relation == "within_radius" else coverage_by_polygon)[pk] += 1
            polygon_category_keys[pk][status].append(key)
            if status == "nearest_candidate" and len(candidates) > 1:
                polygon_category_keys[pk]["nearest_competing"].append(key)
        row.update(status=status, candidate_count=len(candidates),
                   nearest_distance_m=candidates[0][2] if candidates else None)
        counts[status] += 1
    for row in polygons:
        row["covering_point_count"] = coverage_by_polygon[row["polygon_key"]]
        row["radius_candidate_point_count"] = nearest_by_polygon[row["polygon_key"]]
        category = polygon_category_keys[row["polygon_key"]]
        row["point_keys_by_evidence"] = {state: category[state] for state in (
            "interior_unique", "boundary_unique", "multiple_candidates", "nearest_candidate", "nearest_competing")}
        row["point_counts_by_evidence"] = {state: len(keys) for state, keys in row["point_keys_by_evidence"].items()}
        row["zero_direct_covering_points"] = (row["covering_point_count"] == 0) if row["status"] == "valid" else None
        row["zero_unique_interior_points"] = (not category["interior_unique"]) if row["status"] == "valid" else None
    valid_points = len(cases) - counts["invalid"]
    valid_polygons = len(gkeys)
    if valid_points + counts["invalid"] != len(cases):
        raise AssertionError("Point denominator invariant")
    warnings = ["No automatic assignment or attribute transfer; candidate counts are not identity or accuracy measures.",
                "No grid-statistic allocation; points are observations or representative markers.",
                "Local approximate metre distances; projected straight segments and transformation precision can affect near-boundary/radius decisions."]
    if point_semantics == "representative":
        warnings.append("Representative points are locations, not proof the represented entity is contained in the polygon.")
    if not valid_points or not valid_polygons:
        warnings.append("At least one input has no valid geometry; inspect source and CRS diagnostics.")
    if any(row["precision_notice"] for row in cases):
        warnings.append("Some transformed points are within 1 cm of a projected boundary; inspect original CRS and accuracy before interpreting.")
    result = {"schema": SCHEMA,
              "metadata": {"point_crs": pcrs.to_string(), "polygon_crs": gcrs.to_string(),
                           "point_crs_origin": p_origin, "polygon_crs_origin": g_origin,
                           "distance_crs": local.to_string() if local else None, "display_crs": "EPSG:4326",
                           "bounds_wgs84": bounds, "point_semantics": point_semantics, "radius_m": radius_m,
                           "point_source_sha256": _sha(pc), "polygon_source_sha256": _sha(gc),
                           "distance_method": "local_aeqd_approximate_metre", "topology_method": "polygon_native_crs_covers_contains",
                           "extent_limit_km": MAX_EXTENT_RADIUS_M / 1000},
              "counts": {"points_total": len(cases), "points_valid": valid_points, "points_invalid": counts["invalid"],
                         "polygons_total": len(polygons), "polygons_valid": valid_polygons,
                         "polygons_invalid": len(polygons) - valid_polygons,
                         **{state: counts[state] for state in STATES}, "candidate_edges": edge_count,
                         "nearest_competing_points": sum(row["status"] == "nearest_candidate" and row["candidate_count"] > 1 for row in cases),
                         "point_duplicate_id_rows": sum(row["duplicate_id"] for row in cases),
                         "point_duplicate_geometry_rows": sum(row["duplicate_geometry"] for row in cases),
                         "polygon_duplicate_id_rows": sum(row["duplicate_id"] for row in polygons),
                         "polygon_duplicate_geometry_rows": sum(row["duplicate_geometry"] for row in polygons),
                         "precision_notice_rows": sum(row["precision_notice"] for row in cases),
                         "polygons_zero_direct_covering_points": sum(row["zero_direct_covering_points"] is True for row in polygons),
                         "polygons_zero_unique_interior_points": sum(row["zero_unique_interior_points"] is True for row in polygons),
                         "polygons_multiple_unique_interior_points": sum(row["point_counts_by_evidence"]["interior_unique"] > 1 for row in polygons)},
              "cases": cases, "polygons": polygons, "warnings": warnings}
    result["sha256"] = _sha(result)
    return result


def _csv_safe(value):
    """Escape spreadsheet formulas without mutating raw JSON; IDs with leading whitespace included."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, str) and value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def export_point_csv(result):
    """One evidence row per point/candidate; points with no candidate remain present."""
    if result.get("schema") != SCHEMA:
        raise ValueError("Unsupported point audit result")
    if result.get("sha256") != _sha({key: value for key, value in result.items() if key != "sha256"}):
        raise ValueError("Point audit SHA256 mismatch; rebuild the evidence")
    fields = ["audit_sha256", "point_key", "point_source_id", "point_status", "invalid_reason", "point_source_geometry_json",
              "point_wgs84_geometry_json", "duplicate_id", "duplicate_geometry", "precision_notice", "candidate_count",
              "polygon_key", "polygon_source_id", "relation", "distance_m", "radius_m", "point_crs", "polygon_crs"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for row in result["cases"]:
        for candidate in row["candidates"] or [{}]:
            record = {"audit_sha256": result["sha256"], "point_key": row["point_key"], "point_source_id": row["source_id"],
                      "point_status": row["status"], "invalid_reason": row["invalid_reason"],
                      "point_source_geometry_json": _json(row["source_geometry"]), "point_wgs84_geometry_json": _json(row["geometry"]),
                      "duplicate_id": row["duplicate_id"], "duplicate_geometry": row["duplicate_geometry"],
                      "precision_notice": row["precision_notice"], "candidate_count": row["candidate_count"],
                      "polygon_key": candidate.get("polygon_key"), "polygon_source_id": candidate.get("source_id"),
                      "relation": candidate.get("relation"), "distance_m": candidate.get("distance_m"),
                      "radius_m": result["metadata"]["radius_m"], "point_crs": result["metadata"]["point_crs"],
                      "polygon_crs": result["metadata"]["polygon_crs"]}
            writer.writerow({key: _csv_safe(value) for key, value in record.items()})
    return stream.getvalue()
