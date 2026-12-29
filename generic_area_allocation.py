"""Local areal allocation of explicitly additive totals (uniform-area assumption).

An overlap weight is intersection / original source area, never renormalized.
The output is estimated allocation, not measured target values or a join.
"""
from collections import defaultdict
import csv
import io
import math

from pyproj import CRS
from pyproj.exceptions import ProjError
from shapely.errors import GEOSException
from shapely.strtree import STRtree
from shapely.geometry import shape
from shapely import force_2d

from generic_point_review import (_collection, _crs, _features, _local_crs, _converter,
                                  _bounds_finite, _number, _sha, _csv_safe, WGS84,
                                  MAX_EDGES, MAX_EXTENT_RADIUS_M)

SCHEMA = "additive-area-allocation/1"
RELATIVE_AREA_TOL = 1e-12


def _rows(collection, role, crs):
    rows, native, geo = _features(collection, "polygon", crs)
    geometries = {}
    for row in rows:
        old = row.pop("polygon_key")
        key = role + old[len("polygon"):]
        row[f"{role}_key"] = key
        if row["status"] != "valid":
            raise ValueError(f"Invalid {role} geometry: {key} (ID {row['source_id']!r}): {row['invalid_reason']}; allocation stopped")
        if row["duplicate_id"]:
            raise ValueError(f"Duplicate {role} ID: {key} (ID {row['source_id']!r}); resolve duplicate IDs before allocation")
        geometries[key] = geo[old]
    return rows, geometries


def _area_tolerance(area):
    # Never used to ignore positive overlap. Used only for floating point sums.
    return max(RELATIVE_AREA_TOL * area, 16 * math.ulp(area))


def _sum(numbers, label):
    try:
        value = math.fsum(numbers)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"Non-finite {label}; check numeric field magnitude") from exc
    if not math.isfinite(value):
        raise ValueError(f"Non-finite {label}; check numeric field magnitude")
    return value


def _project(rows, geo, role, project):
    projected = []
    for row in rows:
        key = row[f"{role}_key"]
        try:
            geom = project(geo[key])
            if not _bounds_finite(geom) or not geom.is_valid or not math.isfinite(geom.area) or geom.area <= 0:
                raise ValueError("nonpositive or invalid equal-area geometry")
        except (ValueError, GEOSException, ProjError) as exc:
            raise ValueError(f"Invalid {role} geometry after equal-area projection: {key}; allocation stopped") from exc
        projected.append(geom)
        row["area_m2"] = float(geom.area)
    return projected


def _id(row, role):
    return f"{row[f'{role}_key']} (ID {row['source_id']!r})"


def _source_overlap(geoms, tree, rows):
    for i, geom in enumerate(geoms):
        for candidate in tree.query(geom, predicate="intersects"):
            j = int(candidate)
            if j <= i:
                continue
            area = float(geom.intersection(geoms[j]).area)
            if area > 0:
                raise ValueError(f"Positive-area source overlap: {_id(rows[i], 'source')} and {_id(rows[j], 'source')} ({area:.12g} m²); allocation stopped to prevent double counting")


def _target_overlap(geoms, tree, rows, source_geoms, source_tree, sources):
    outside = []
    for i, geom in enumerate(geoms):
        for candidate in tree.query(geom, predicate="intersects"):
            j = int(candidate)
            if j <= i:
                continue
            overlap = geom.intersection(geoms[j])
            area = float(overlap.area)
            if area <= 0:
                continue
            for s in source_tree.query(overlap, predicate="intersects"):
                k = int(s)
                active_area = float(overlap.intersection(source_geoms[k]).area)
                if active_area > 0:
                    raise ValueError(f"Positive-area target overlap within {_id(sources[k], 'source')}: {_id(rows[i], 'target')} and {_id(rows[j], 'target')} ({active_area:.12g} m²); allocation stopped to prevent double counting")
            outside.append({"target_key_a": rows[i]["target_key"], "target_key_b": rows[j]["target_key"],
                            "overlap_area_m2": area})
            if len(outside) > MAX_EDGES:
                raise ValueError("Target overlap diagnostic limit exceeded; subset the study area before allocation")
    return outside


def allocate_area(source_collection, target_collection, source_crs=None, target_crs=None,
                  field=None, semantics=None, *, _native_area_crs=None):
    """Estimate one nonnegative additive total field over nonoverlapping support areas.

    Invalid geometries/values fail closed; source overlaps fail globally, target
    overlaps only fail where they intersect source support by positive area.
    Boundaries alone never allocate mass. No hidden geometry repair/snap or normalized
    transfer. Equal-area local transformed straight-segment geometry is approximate.
    """
    if semantics != "additive_total":
        raise ValueError("Explicit additive_total semantics required; rates, averages, percentages and non-additive fields are unsupported")
    if not isinstance(field, str) or not field.strip():
        raise ValueError("Select one source numeric additive-total field")
    source_collection = _collection(source_collection, "Source polygons")
    target_collection = _collection(target_collection, "Target polygons")
    scrs, s_origin = _crs(source_collection, source_crs)
    tcrs, t_origin = _crs(target_collection, target_crs)
    sources, sw = _rows(source_collection, "source", scrs)
    targets, tw = _rows(target_collection, "target", tcrs)
    if not sources:
        raise ValueError("Source contains no polygons; nothing to allocate")
    for row in sources:
        props = row["properties"]
        value = props.get(field) if isinstance(props, dict) else None
        if value is None:
            raise ValueError(f"Missing additive-total field {field!r}: {_id(row, 'source')}; missing is not zero")
        if not _number(value) or value < 0:
            raise ValueError(f"Nonnegative finite numeric additive total required for {field!r}: {_id(row, 'source')}; booleans and numeric strings are not accepted")
        if isinstance(value, int) and value > 2**53:
            raise ValueError(f"Integer additive total exceeds exact double-precision range: {_id(row, 'source')}")
        row["value"] = value
    source_total = _sum((row["value"] for row in sources), "source totals")
    # Reuse point-audit local extent guard; use local LAEA rather than its AEQD.
    _, bounds = _local_crs(list(sw.values()) + list(tw.values()))
    lon = (bounds[0] + bounds[2]) / 2
    lat = (bounds[1] + bounds[3]) / 2
    laea = CRS.from_proj4(f"+proj=laea +lat_0={lat:.12f} +lon_0={lon:.12f} +datum=WGS84 +units=m +no_defs +type=crs")
    project = _converter(WGS84, laea)
    if _native_area_crs is None:
        sg = _project(sources, sw, "source", project)
        tg = _project(targets, tw, "target", project)
    else:
        # Only the raster comparison calls this private pathway. It keeps both
        # models in the original metric raster CRS and avoids round trips.
        laea = CRS.from_user_input(_native_area_crs)
        if (not laea.is_projected or len(laea.axis_info)!=2 or any(a.unit_conversion_factor!=1 for a in laea.axis_info)
                or not scrs.equals(laea, ignore_axis_order=True) or not tcrs.equals(laea, ignore_axis_order=True)):
            raise ValueError("Both polygon layers must already use the native projected metre raster CRS")
        def native(rows):
            geoms=[]
            for row in rows:
                g=force_2d(shape(row["source_geometry"]))
                if not g.is_valid or not _bounds_finite(g) or not math.isfinite(g.area) or g.area<=0:
                    raise ValueError("Invalid native polygon area")
                row["area_m2"]=float(g.area);geoms.append(g)
            return geoms
        sg,tg=native(sources),native(targets)
    stree, ttree = STRtree(sg), STRtree(tg)
    edges = []
    by_source, by_target = defaultdict(list), defaultdict(list)
    boundary_pairs = 0
    try:
        _source_overlap(sg, stree, sources)
        outside_overlaps = _target_overlap(tg, ttree, targets, sg, stree, sources)
        for i, geom in enumerate(sg):
            row = sources[i]
            for candidate in sorted(int(k) for k in ttree.query(geom, predicate="intersects")):
                j = candidate
                area = float(geom.intersection(tg[j]).area)
                if not math.isfinite(area):
                    raise ValueError("Non-finite intersection area; allocation stopped")
                if area <= 0:
                    boundary_pairs += 1
                    continue
                weight = area / row["area_m2"]
                allocation = row["value"] * weight
                if not math.isfinite(weight) or not math.isfinite(allocation):
                    raise ValueError("Non-finite intersection weight or allocation; check source units")
                edge = {"source_key": row["source_key"], "target_key": targets[j]["target_key"],
                        "intersection_area_m2": area, "weight": weight, "allocation": allocation}
                edges.append(edge)
                by_source[i].append(edge)
                by_target[j].append(edge)
                if len(edges) > MAX_EDGES:
                    raise ValueError("Area allocation edge limit exceeded; subset the study area")
    except GEOSException as exc:
        raise ValueError("Geometry intersection failed; check source topology and projection; allocation stopped") from exc
    for i, row in enumerate(sources):
        group = by_source[i]
        area = _sum((edge["intersection_area_m2"] for edge in group), "source intersection areas")
        tol = _area_tolerance(row["area_m2"])
        if area - row["area_m2"] > tol:
            raise ValueError(f"Source coverage exceeds area: {_id(row, 'source')}; allocation stopped")
        allocated = _sum((edge["allocation"] for edge in group), "source allocations")
        residual = row["value"] - allocated
        fraction = area / row["area_m2"]
        coverage = "uncovered" if not group else "full" if abs(area - row["area_m2"]) <= tol else "partial"
        row.update(intersection_area_m2=area, coverage_fraction=fraction, residual_fraction=1-fraction,
                   coverage_status=coverage, area_tolerance_m2=tol, allocated=allocated,
                   residual=residual, edge_count=len(group), target_keys=[edge["target_key"] for edge in group])
    for j, row in enumerate(targets):
        group = by_target[j]
        area = _sum((edge["intersection_area_m2"] for edge in group), "target intersection areas")
        tol = _area_tolerance(row["area_m2"])
        if area - row["area_m2"] > tol:
            raise ValueError(f"Target coverage exceeds area: {_id(row, 'target')}; allocation stopped")
        row.update(intersection_area_m2=area, coverage_fraction=area/row["area_m2"], area_tolerance_m2=tol,
                   allocated=_sum((edge["allocation"] for edge in group), "target allocations"),
                   edge_count=len(group), source_keys=[edge["source_key"] for edge in group])
    allocated = _sum((edge["allocation"] for edge in edges), "allocated totals")
    residual = _sum((row["residual"] for row in sources), "residual totals")
    source_area = _sum((row["area_m2"] for row in sources), "source areas")
    covered_area = _sum((edge["intersection_area_m2"] for edge in edges), "covered source areas")
    tolerance = max(source_total*RELATIVE_AREA_TOL, 16*math.ulp(source_total))
    error = _sum((source_total, -allocated, -residual), "conservation error")
    target_sum = _sum((row["allocated"] for row in targets), "target total allocations")
    if abs(error) > tolerance or abs(target_sum-allocated) > tolerance:
        raise ValueError("Numerical conservation invariant failed; allocation stopped")
    warnings = ["Uniform area-weighted allocation of additive totals only; not observed target values, densities, rates, probabilities or validated building estimates.",
                "No renormalization: uncovered source mass is kept as residual; zero inputs remain zero.",
                "Local Lambert azimuthal equal-area projected straight-segment approximations; datum and vertex segmentation affect exact boundary/area decisions.",
                "Only numerical sum tolerance (1e-12 relative or 16 ULP) is permitted; positive-area overlaps are never silently ignored. Tiny signed residuals/fractions may reflect floating-point arithmetic.",
                "Source and target boundaries must be valid in their supplied CRSs and after projection; no geometry snapping, repair, or automatic harmonization."]
    if _native_area_crs is not None:
        warnings[2]="Native projected planar area (metre CRS, not necessarily equal-area or geodesic); no coordinate round trip in the comparison."
    if outside_overlaps:
        warnings.append("Target overlap outside all source supports was detected; no double allocation occurs within current source coverage.")
    if not targets:
        warnings.append("Target layer is empty; all source totals remain unallocated.")
    result = {"schema": SCHEMA,
              "metadata": {"source_crs": scrs.to_string(), "target_crs": tcrs.to_string(),
                           "source_crs_origin": s_origin, "target_crs_origin": t_origin, "area_crs": laea.to_string(),
                           "display_crs": "EPSG:4326", "bounds_wgs84": bounds, "field": field, "semantics": semantics,
                           "method": "uniform_area_intersection_over_source_area", "extent_limit_km": MAX_EXTENT_RADIUS_M/1000,
                           "source_sha256": _sha(source_collection), "target_sha256": _sha(target_collection),
                           "tolerance_relative": RELATIVE_AREA_TOL, "tolerance_ULP": 16},
              "counts": {"sources_total": len(sources), "targets_total": len(targets), "edges": len(edges),
                         "boundary_only_pairs": boundary_pairs, "outside_source_target_overlap_pairs": len(outside_overlaps),
                         "source_full": sum(r["coverage_status"] == "full" for r in sources),
                         "source_partial": sum(r["coverage_status"] == "partial" for r in sources),
                         "source_uncovered": sum(r["coverage_status"] == "uncovered" for r in sources),
                         "zero_value_sources": sum(r["value"] == 0 for r in sources),
                         "target_uncovered": sum(r["edge_count"] == 0 for r in targets)},
              "sources": sources, "targets": targets, "edges": edges, "outside_source_target_overlaps": outside_overlaps,
              "totals": {"source_total": source_total, "allocated_total": allocated, "residual_total": residual,
                         "target_allocated_total": target_sum, "conservation_error": error, "tolerance": tolerance,
                         "source_area_m2": source_area, "covered_area_m2": covered_area,
                         "coverage_fraction": covered_area/source_area}, "warnings": warnings}
    result["sha256"] = _sha(result)
    return result


def export_area_csv(result):
    """One record per edge, or uncovered source/target; sealed JSON retains raw geometry."""
    if result.get("schema") != SCHEMA:
        raise ValueError("Unsupported area allocation result")
    if result.get("sha256") != _sha({key: value for key, value in result.items() if key != "sha256"}):
        raise ValueError("Area allocation SHA256 mismatch; rebuild the evidence")
    fields = ["audit_sha256", "row_type", "field", "source_key", "source_id", "target_key", "target_id",
              "intersection_area_m2", "weight", "allocation", "source_area_m2", "source_value",
              "source_allocated", "source_residual", "source_coverage_fraction", "target_area_m2",
              "target_allocated", "target_coverage_fraction"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    sources = {row["source_key"]: row for row in result["sources"]}
    targets = {row["target_key"]: row for row in result["targets"]}
    def write(kind, s=None, t=None, edge=None):
        s, t, edge = s or {}, t or {}, edge or {}
        row = {"audit_sha256": result["sha256"], "row_type": kind, "field": result["metadata"]["field"],
               "source_key": s.get("source_key"), "source_id": s.get("source_id"), "target_key": t.get("target_key"),
               "target_id": t.get("source_id"), "intersection_area_m2": edge.get("intersection_area_m2"),
               "weight": edge.get("weight"), "allocation": edge.get("allocation"), "source_area_m2": s.get("area_m2"),
               "source_value": s.get("value"), "source_allocated": s.get("allocated"), "source_residual": s.get("residual"),
               "source_coverage_fraction": s.get("coverage_fraction"), "target_area_m2": t.get("area_m2"),
               "target_allocated": t.get("allocated"), "target_coverage_fraction": t.get("coverage_fraction")}
        writer.writerow({key: _csv_safe(value) for key, value in row.items()})
    for edge in result["edges"]:
        write("edge", sources[edge["source_key"]], targets[edge["target_key"]], edge)
    for row in sources.values():
        if not row["edge_count"]:
            write("source_uncovered", s=row)
    for row in targets.values():
        if not row["edge_count"]:
            write("target_uncovered", t=row)
    return stream.getvalue()
