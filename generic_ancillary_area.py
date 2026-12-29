"""Conservative polygonal ancillary-density interpolation with a uniform baseline.

A user-supplied nonnegative weight *density* is constant within each disjoint
auxiliary polygon. The complete source support determines each denominator.
This is a deterministic model, not recovered observations or an accuracy claim.
"""
from collections import defaultdict
import csv
import hashlib
import io
import json
import math

from pyproj import CRS
from shapely.geometry import shape
from shapely.strtree import STRtree
from shapely.errors import GEOSException
from generic_area_allocation import allocate_area, _rows, _project, _id, _sum, _area_tolerance
from generic_point_review import (_collection, _crs, _local_crs, _converter, _json,
                                  _sha, _number, _csv_safe, WGS84, MAX_EDGES)
from generic_grid_support import _unique_pairs

SCHEMA = "ancillary-area-comparison/1"
LIMIT = 8 * 1024 * 1024
CONFIG_KEYS = {"source_crs", "target_crs", "ancillary_crs", "field", "semantics",
               "value_unit", "weight_mode", "weight_field", "weight_unit",
               "coverage_mode", "metadata_reference", "confirmed"}


def _parse(raw, name, limit=LIMIT):
    if not isinstance(raw, str) or not 0 < len(raw.encode("utf8")) <= limit:
        raise ValueError(f"{name}: provide original UTF-8 JSON text within the size limit")
    try:
        return json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{name}: invalid or ambiguous JSON") from exc


def _text(value, label, maximum=500):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        raise ValueError(f"Provide explicit {label}")
    return value


def _product(area, density):
    value = area * density
    if not math.isfinite(value) or (area > 0 and density > 0 and value == 0):
        raise ValueError("Density-weighted area outside numeric range; rescale relative densities")
    return value


def _disjoint(geometries, rows, tree):
    for i, g in enumerate(geometries):
        for j in tree.query(g, predicate="intersects"):
            j = int(j)
            if j > i and g.intersection(geometries[j]).area > 0:
                raise ValueError(f"Positive-area ancillary overlap: {_id(rows[i], 'ancillary')} and {_id(rows[j], 'ancillary')}; resolve before weighting")


def compare_ancillary(source_raw, target_raw, ancillary_raw, config):
    if not isinstance(config, dict) or set(config) != CONFIG_KEYS or config["confirmed"] is not True:
        raise ValueError("Confirm the additive field, density assumptions, coverage and metadata before analysis")
    if config["weight_mode"] not in ("density", "mask"):
        raise ValueError("Select numeric density or equal-density support mask")
    if config["coverage_mode"] not in ("complete_classification", "documented_outside_zero"):
        raise ValueError("Choose complete classification or documented absence-as-zero support")
    unit = _text(config["value_unit"], "source total unit", 80)
    weight_unit = _text(config["weight_unit"], "relative density unit", 80)
    reference = _text(config["metadata_reference"], "auxiliary metadata reference")
    field = config["weight_field"]
    if config["weight_mode"] == "density":
        _text(field, "numeric density field", 200)
    elif field is not None or weight_unit != "1":
        raise ValueError("Mask density must be exactly 1 (no numeric field)")
    raw = {"source": source_raw, "target": target_raw, "ancillary": ancillary_raw}
    docs = {k:_collection(_parse(v, k), k) for k,v in raw.items()}
    for k in docs:
        _text(config[k+"_crs"], k+" CRS", 500)
    base = allocate_area(docs["source"], docs["target"], config["source_crs"],
                         config["target_crs"], config["field"], config["semantics"])
    if not base["targets"]:
        raise ValueError("At least one target polygon is required for a method comparison")
    ac, ac_origin = _crs(docs["ancillary"], config["ancillary_crs"])
    ancillary, aw = _rows(docs["ancillary"], "ancillary", ac)
    if not ancillary:
        raise ValueError("Ancillary layer is empty; choose documented coverage, not missing data")
    # Same equal-area projection and straight-segment geometry as the baseline.
    project = _converter(WGS84, CRS.from_user_input(base["metadata"]["area_crs"]))
    _local_crs(list(aw.values()) + [shape(r["geometry"]) for r in base["sources"]+base["targets"]])
    ag = _project(ancillary, aw, "ancillary", project)
    sg = [project(shape(r["geometry"])) for r in base["sources"]]
    tg = [project(shape(r["geometry"])) for r in base["targets"]]
    atree, ttree = STRtree(ag), STRtree(tg)
    for row in ancillary:
        if config["weight_mode"] == "mask":
            density = 1
        else:
            density = (row["properties"] or {}).get(field)
            if not _number(density) or density < 0 or isinstance(density, int) and density > 2**53:
                raise ValueError(f"Missing, invalid or negative ancillary density: {_id(row, 'ancillary')}; missing is not zero")
        row["density"] = density
    fragments, contributions, edges, source_rows, target_rows = [], [], [], [], []
    base_edges = {(e["source_key"],e["target_key"]): e for e in base["edges"]}
    by_s = defaultdict(list)
    by_t = defaultdict(list)
    try:
        _disjoint(ag, ancillary, atree)
        for i, geometry in enumerate(sg):
            source = base["sources"][i]
            key, total = source["source_key"], source["value"]
            pieces = []
            for j in sorted(map(int, atree.query(geometry, predicate="intersects"))):
                piece = geometry.intersection(ag[j])
                area = float(piece.area)
                if area <= 0:
                    continue
                density = ancillary[j]["density"]
                weighted = _product(area, density)
                record = {"source_key":key, "ancillary_key":ancillary[j]["ancillary_key"],
                          "intersection_area_m2":area,"density":density,"weighted_area":weighted}
                fragments.append(record)
                pieces.append((piece, record))
                if len(fragments) > MAX_EDGES:
                    raise ValueError("Source/ancillary relationship limit exceeded")
            covered = _sum((r["intersection_area_m2"] for _,r in pieces), "classified source area")
            tol = _area_tolerance(source["area_m2"])
            if covered-source["area_m2"] > tol:
                raise ValueError(f"Ancillary coverage exceeds source area: {key}")
            unknown = source["area_m2"]-covered
            if config["coverage_mode"] == "complete_classification" and unknown > tol:
                raise ValueError(f"Incomplete ancillary classification: {key} has {unknown:.9g} m² unclassified; do not treat unknown as zero")
            denominator = _sum((r["weighted_area"] for _,r in pieces), "full-source density-weighted area")
            if total > 0 and denominator <= 0:
                raise ValueError(f"Zero ancillary weight for positive source total: {key}; cannot allocate without a defensible denominator")
            by_edge = defaultdict(list)
            for piece, r in pieces:
                for j in sorted(map(int,ttree.query(piece, predicate="intersects"))):
                    area = float(piece.intersection(tg[j]).area)
                    if area <= 0:
                        continue
                    target_key = base["targets"][j]["target_key"]
                    if (key,target_key) not in base_edges:
                        raise ValueError("Weighted intersection has no uniform baseline edge; geometry precision issue")
                    weighted = _product(area,r["density"])
                    contribution = {"source_key":key,"target_key":target_key,
                                    "ancillary_key":r["ancillary_key"],"intersection_area_m2":area,
                                    "density":r["density"],"weighted_area":weighted}
                    contributions.append(contribution);by_edge[target_key].append(contribution)
                    if len(contributions)>MAX_EDGES:
                        raise ValueError("Triple-intersection relationship limit exceeded")
            # Include baseline edges with no positive ancillary weight, explicitly.
            for j in sorted(map(int,ttree.query(geometry,predicate="intersects"))):
                target_key=base["targets"][j]["target_key"]
                b=base_edges.get((key,target_key))
                if not b:
                    continue
                support = _sum((x["weighted_area"] for x in by_edge[target_key]), "edge weight")
                fraction = support / denominator if denominator > 0 else None
                estimated = total * fraction if fraction is not None else 0.0
                edge = {**b, "weighted_area":support,"source_denominator":denominator,
                        "ancillary_fraction":fraction,"uniform_estimate":b["allocation"],
                        "ancillary_estimate":estimated,"difference":estimated-b["allocation"],
                        "contribution_count":len(by_edge[target_key])}
                if not math.isfinite(estimated):
                    raise ValueError("Non-finite weighted allocation")
                edges.append(edge);by_s[key].append(edge);by_t[target_key].append(edge)
            used = _sum((e["weighted_area"] for e in by_s[key]),"allocated density-weighted area")
            if used-denominator > max(denominator*1e-12,16*math.ulp(denominator)):
                raise ValueError(f"Target weighted support exceeds source denominator: {key}")
            estimated = _sum((e["ancillary_estimate"] for e in by_s[key]),"source weighted estimate")
            residual = total-estimated
            source_rows.append({**source,"classified_area_m2":covered,
                                "classified_fraction":covered/source["area_m2"],
                                "outside_ancillary_area_m2":unknown,
                                "full_source_weighted_area":denominator,
                                "target_weighted_area":used,
                                "weighted_support_fraction":used/denominator if denominator>0 else None,
                                "uniform_estimate":source["allocated"],
                                "uniform_residual":source["residual"],
                                "ancillary_estimate":estimated,"ancillary_residual":residual,
                                "difference":estimated-source["allocated"]})
    except GEOSException as exc:
        raise ValueError("Ancillary overlay failed; check topology and projection; no geometry repaired") from exc
    for target in base["targets"]:
        group = by_t[target["target_key"]]
        estimate = _sum((e["ancillary_estimate"] for e in group),"target weighted estimate")
        # No source support -> unknown; actual numeric zeros are still retained
        # on targets with source intersection and confirmed zero density.
        target_rows.append({**target,
                            "uniform_estimate":target["allocated"] if group else None,
                            "ancillary_estimate":estimate if group else None,
                            "difference":estimate-target["allocated"] if group else None,
                            "comparison_status":("partial_source_support" if target["area_m2"]-target["intersection_area_m2"]>target["area_tolerance_m2"] else "full_source_support") if group else "outside_source_support",
                            "weighted_area":_sum((e["weighted_area"] for e in group),"target weighted area")})
    allocated = _sum((e["ancillary_estimate"] for e in edges),"weighted allocated total")
    residual = _sum((s["ancillary_residual"] for s in source_rows),"weighted residual total")
    error = _sum((base["totals"]["source_total"],-allocated,-residual),"weighted conservation error")
    target_total = _sum((r["ancillary_estimate"] for r in target_rows if r["ancillary_estimate"] is not None),"weighted target total")
    if abs(error)>base["totals"]["tolerance"] or abs(target_total-allocated)>base["totals"]["tolerance"]:
        raise ValueError("Weighted conservation invariant failed")
    result = {"schema":SCHEMA,"config":config,
              "metadata":{"source_raw_sha256":hashlib.sha256(source_raw.encode("utf8")).hexdigest(),
                          "target_raw_sha256":hashlib.sha256(target_raw.encode("utf8")).hexdigest(),
                          "ancillary_raw_sha256":hashlib.sha256(ancillary_raw.encode("utf8")).hexdigest(),
                          "source_canonical_sha256":_sha(docs["source"]),"target_canonical_sha256":_sha(docs["target"]),
                          "ancillary_canonical_sha256":_sha(docs["ancillary"]),
                          "baseline_sha256":base["sha256"],"area_crs":base["metadata"]["area_crs"],
                          "source_crs":base["metadata"]["source_crs"],"target_crs":base["metadata"]["target_crs"],
                          "ancillary_crs":ac.to_string(),"ancillary_crs_origin":ac_origin,
                          "method":"constant_density_polygon_overlap_over_full_source_weight",
                          "value_unit":unit,"relative_density_unit":weight_unit,"metadata_reference":reference,
                          "display_crs":"EPSG:4326"},
              "totals":{"source_total":base["totals"]["source_total"],"uniform_allocated":base["totals"]["allocated_total"],
                        "uniform_residual":base["totals"]["residual_total"],"ancillary_allocated":allocated,
                        "ancillary_residual":residual,"difference":allocated-base["totals"]["allocated_total"],
                        "uniform_conservation_error":base["totals"]["conservation_error"],
                        "ancillary_conservation_error":error,"tolerance":base["totals"]["tolerance"],
                        "source_area_m2":base["totals"]["source_area_m2"],
                        "classified_area_m2":_sum((r["classified_area_m2"] for r in source_rows),"total classified area"),
                        "unclassified_area_m2":_sum((r["outside_ancillary_area_m2"] for r in source_rows),"total outside ancillary area"),
                        "source_count":len(source_rows),"target_count":len(target_rows),
                        "ancillary_count":len(ancillary),"edge_count":len(edges),"contribution_count":len(contributions)},
              "sources":source_rows,"targets":target_rows,"ancillary":ancillary,"edges":edges,
              "source_ancillary_fragments":fragments,"triple_intersections":contributions,
              "outside_source_target_overlaps":base["outside_source_target_overlaps"],
              "limitations":["Both outputs are estimates under different within-source support assumptions, not target observations. Difference is model sensitivity, not calibrated uncertainty or error.",
                             "Weights are user-provided constant nonnegative densities or equal-density mask. No fitted density, validation, floor-area inference or hidden renormalization.",
                             "Only explicit documented outside-as-zero coverage permits sparse ancillary data; otherwise incomplete classification blocks. Documentation is user-confirmed, not authenticated.",
                             "The denominator integrates over the entire source, including outside targets. Residuals are retained; targets outside source support remain null. Partial target coverage estimates only the contribution from known source supports, not a complete target total.",
                             "Local equal-area straight-segment projection is approximate. No snapping, repair or positive-area overlap tolerance.",
                             "Source total and weight completeness cannot prove accuracy. Use independent observations to validate either method."]+base["warnings"]}
    result["sha256"]=_sha(result)
    return result


def _sealed(result):
    if (result.get("schema") not in (SCHEMA,"raster-weighted-area-comparison/1") or result.get("sha256")!=_sha({k:v for k,v in result.items() if k!="sha256"})):
        raise ValueError("Evidence SHA256 mismatch; rebuild from source files")


def export_comparison(result):
    _sealed(result)
    fields=["audit_sha256","row_type","source_key","target_key","source_id","area_m2",
            "source_total","classified_fraction","target_source_coverage_fraction","source_denominator","weighted_area",
            "uniform_estimate","ancillary_estimate","difference","uniform_residual","ancillary_residual","status"]
    output=io.StringIO(newline="")
    writer=csv.DictWriter(output,fieldnames=fields);writer.writeheader()
    for name in ("sources","targets","edges"):
        for r in result[name]:
            writer.writerow({k:_csv_safe(v) for k,v in {
                "audit_sha256":result["sha256"],"row_type":name[:-1],"source_key":r.get("source_key"),
                "target_key":r.get("target_key"),"source_id":r.get("source_id"),"area_m2":r.get("area_m2",r.get("intersection_area_m2")),
                "source_total":r.get("value"),"classified_fraction":r.get("classified_fraction"),
                "target_source_coverage_fraction":r.get("coverage_fraction") if name=="targets" else None,
                "source_denominator":r.get("full_source_weighted_area",r.get("source_denominator")),
                "weighted_area":r.get("weighted_area",r.get("target_weighted_area")),
                "uniform_estimate":r.get("uniform_estimate"),"ancillary_estimate":r.get("ancillary_estimate"),
                "difference":r.get("difference"),"uniform_residual":r.get("uniform_residual"),
                "ancillary_residual":r.get("ancillary_residual"),"status":r.get("comparison_status",r.get("coverage_status"))}.items()})
    geo={"type":"FeatureCollection","features":[
        {"type":"Feature","id":r["target_key"],"geometry":r["geometry"],"properties":{
            "target_key":r["target_key"],"original_id":_json(r["source_id"]) if r["source_id"] is not None else None,
            "uniform_estimate":r["uniform_estimate"],"ancillary_estimate":r["ancillary_estimate"],
            "difference":r["difference"],"source_coverage_fraction":r["coverage_fraction"],"status":r["comparison_status"],"value_unit":result["metadata"]["value_unit"],
            "audit_sha256":result["sha256"]}} for r in result["targets"]]}
    return {"result":result,"evidence_json":_json(result),"csv":output.getvalue(),"target_geojson":_json(geo)}


def reopen_comparison(payload, evidence):
    old=_parse(evidence,"saved evidence",32*1024*1024)
    _sealed(old)
    current=compare_ancillary(**payload)
    if current["sha256"]!=old["sha256"]:
        raise ValueError("Saved comparison does not match recomputed sources and configuration")
    return export_comparison(current)
