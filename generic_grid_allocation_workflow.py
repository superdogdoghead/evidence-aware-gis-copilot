'''Verified handoff from documented grid points to additive area allocation.

The browser provides only source files, explicit settings and a binding to the
checked reconstruction. The server reconstructs support again, checks every
digest, and passes exact generated geometry to the existing allocation engine.
No client-provided replacement support polygons are accepted.
'''
import hashlib
import csv as csv_module
import io
from generic_grid_support import reconstruct_grid
from generic_point_review import _json, _sha, _collection, _csv_safe
from generic_area_allocation import allocate_area, export_area_csv
from generic_ancillary_area import compare_ancillary, export_comparison, _parse

SCHEMA="grid-allocation-workflow/1"
LIMIT=8*1024*1024
BIND={"source_raw_sha256","reconstruction_sha256","support_canonical_sha256"}
SETTINGS={"method","field","semantics","unit","target_crs","confirmed","ancillary"}
AUX={"crs","weight_mode","weight_field","weight_unit","coverage_mode","metadata_reference"}
RASTER={"crs","band","weight_mode","weight_unit","metadata_reference"}

def _raw_sha(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()

def _label(value,label,maximum=500):
    if not isinstance(value,str) or not 1<=len(value.strip())<=maximum:
        raise ValueError(f"Provide explicit {label}")
    return value

def grid_binding(reconstructed):
    evidence=reconstructed["evidence"]
    raw_hash=_raw_sha(reconstructed["support_json"])
    if raw_hash!=evidence["support_canonical_sha256"]:
        raise ValueError("Reconstructed support serialization differs from its canonical hash")
    return {"source_raw_sha256":evidence["source_raw_sha256"],
            "reconstruction_sha256":evidence["sha256"],
            "support_canonical_sha256":raw_hash}

def _target_support_status(r):
    return ("outside_source_support" if not r["edge_count"] else
            "full_source_support" if abs(r["area_m2"]-r["intersection_area_m2"])<=r["area_tolerance_m2"] else
            "partial_source_support")

def _uniform_csv(result,unit):
    # Preserve the expert audit CSV's row types, edge weights and audit hash,
    # but distinguish no source support from a measured/numeric zero estimate.
    reader=csv_module.DictReader(io.StringIO(export_area_csv(result)))
    stream=io.StringIO(newline="")
    writer=csv_module.DictWriter(stream,fieldnames=[*reader.fieldnames,"target_support_status","value_unit"])
    writer.writeheader()
    statuses={r["target_key"]:_target_support_status(r) for r in result["targets"]}
    for row in reader:
        status=statuses.get(row["target_key"],"")
        if status=="outside_source_support":row["target_allocated"]=""
        writer.writerow({**row,"target_support_status":status,"value_unit":_csv_safe(unit)})
    return stream.getvalue()

def _uniform_geo(result,unit):
    features=[]
    for r in result["targets"]:
        fraction=r["coverage_fraction"]
        status=_target_support_status(r)
        features.append({"type":"Feature","id":r["target_key"],"geometry":r["geometry"],"properties":{
            "target_key":r["target_key"],"original_id":_json(r["source_id"]) if r["source_id"] is not None else None,
            "uniform_estimate":r["allocated"] if r["edge_count"] else None,
            "source_coverage_fraction":fraction,"status":status,"value_unit":unit,"audit_sha256":result["sha256"]}})
    return _json({"type":"FeatureCollection","features":features})

def run_workflow(grid_raw,grid_config,checked_binding,target_raw,allocation_config,ancillary_raw=None):
    if not isinstance(checked_binding,dict) or set(checked_binding)!=BIND:
        raise ValueError("A checked grid binding is required before allocation")
    if not isinstance(allocation_config,dict) or set(allocation_config)!=SETTINGS or allocation_config["confirmed"] is not True:
        raise ValueError("Confirm additive semantics, field, units and target CRS before allocation")
    if allocation_config["semantics"]!="additive_total":
        raise ValueError("The workflow transfers additive source totals only")
    field=_label(allocation_config["field"],"additive source field",200)
    unit=_label(allocation_config["unit"],"source total unit",80)
    target_crs=_label(allocation_config["target_crs"],"target CRS",5000)
    # Always reconstruct from original bytes and settings in the same API call.
    grid=reconstruct_grid(grid_raw,grid_config)
    verified=grid_binding(grid)
    if verified!=checked_binding:
        raise ValueError("Checked grid binding does not match reconstructed source bytes, settings and support output")
    source=_collection(_parse(grid["support_json"],"Rebuilt grid support",32*1024*1024),"Rebuilt grid support")
    target=_collection(_parse(target_raw,"Target polygons",LIMIT),"Target polygons")
    if not target["features"]:
        raise ValueError("At least one target polygon is required")
    if _sha(source)!=verified["support_canonical_sha256"]:
        raise ValueError("Generated source geometry hash mismatch")
    method=allocation_config["method"];aux=allocation_config["ancillary"]
    native_crs=grid["evidence"]["native_crs"]
    if method=="uniform":
        if aux is not None or ancillary_raw is not None:
            raise ValueError("Uniform method does not accept ancillary inputs")
        result=allocate_area(source,target,native_crs,target_crs,field,"additive_total")
        if result["metadata"]["source_sha256"]!=verified["support_canonical_sha256"] or result["metadata"]["target_sha256"]!=_sha(target):
            raise ValueError("Downstream source or target canonical fingerprint mismatch")
        csv=_uniform_csv(result,unit);geo=_uniform_geo(result,unit)
    elif method=="auxiliary":
        if not isinstance(aux,dict) or set(aux)!=AUX or ancillary_raw is None:
            raise ValueError("Auxiliary mode requires the original ancillary polygons and explicit density/coverage settings")
        result=compare_ancillary(grid["support_json"],target_raw,ancillary_raw,{
            "source_crs":native_crs,"target_crs":target_crs,"ancillary_crs":aux["crs"],
            "field":field,"semantics":"additive_total","value_unit":unit,
            "weight_mode":aux["weight_mode"],"weight_field":aux["weight_field"],
            "weight_unit":aux["weight_unit"],"coverage_mode":aux["coverage_mode"],
            "metadata_reference":aux["metadata_reference"],"confirmed":True})
        if (result["metadata"]["source_raw_sha256"]!=verified["support_canonical_sha256"] or
            result["metadata"]["source_canonical_sha256"]!=verified["support_canonical_sha256"] or
            result["metadata"]["target_raw_sha256"]!=_raw_sha(target_raw) or
            result["metadata"]["target_canonical_sha256"]!=_sha(target)):
            raise ValueError("Downstream source or target fingerprint mismatch")
        out=export_comparison(result);csv=out["csv"];geo=out["target_geojson"]
    elif method=="raster":
        if not isinstance(aux,dict) or set(aux)!=RASTER or ancillary_raw is None:
            raise ValueError("Raster mode requires original GeoTIFF base64 and explicit band/weight metadata")
        from generic_raster_weighted import compare_raster
        result=compare_raster(grid["support_json"],target_raw,ancillary_raw,{
            "source_crs":native_crs,"target_crs":target_crs,"raster_crs":aux["crs"],
            "field":field,"semantics":"additive_total","value_unit":unit,"band":aux["band"],
            "weight_mode":aux["weight_mode"],"weight_unit":aux["weight_unit"],
            "metadata_reference":aux["metadata_reference"],"confirmed":True})
        if (result["metadata"]["source_raw_sha256"]!=verified["support_canonical_sha256"] or
            result["metadata"]["source_canonical_sha256"]!=verified["support_canonical_sha256"] or
            result["metadata"]["target_raw_sha256"]!=_raw_sha(target_raw) or
            result["metadata"]["target_canonical_sha256"]!=_sha(target)):
            raise ValueError("Downstream source or target canonical fingerprint mismatch")
        out=export_comparison(result);csv=out["csv"];geo=out["target_geojson"]
    else:
        raise ValueError("Choose uniform, polygon auxiliary or raster allocation")
    if result["sha256"]!=_sha({k:v for k,v in result.items() if k!="sha256"}):
        raise ValueError("Downstream result seal mismatch")
    evidence={"schema":SCHEMA,"allocation_config":allocation_config,
              "grid_binding":verified,"grid_evidence":grid["evidence"],
              "source_support_raw_sha256":_raw_sha(grid["support_json"]),
              "target_raw_sha256":_raw_sha(target_raw),"target_canonical_sha256":_sha(target),
              "ancillary_raw_sha256":_raw_sha(ancillary_raw) if ancillary_raw is not None else None,
              "downstream_sha256":result["sha256"],"downstream_result":result,
              "artifact_sha256":{"support_geojson":_raw_sha(grid["support_json"]),
                                 "target_geojson":_raw_sha(geo),"allocation_csv":_raw_sha(csv)},
              "limitations":["Grid metadata and additive semantics remain user-confirmed. Reconstructed supports do not prove observed distributions.",
                             "The full existing allocation result and its hash are retained. The downstream GIS/CSV carry its audit SHA; this envelope records the exact exported bytes.",
                             "Uniform and auxiliary allocations are estimates. Target support gaps and source residuals remain explicit. No statistical accuracy improvement is claimed.",
                             "Hashes are deterministic evidence checks, not signatures or metadata authentication. Retain the original grid, target and optional ancillary files for recomputation."]}
    if method=="raster":
        evidence["raster_raw_sha256"]=result["metadata"]["raster_raw_sha256"]
        evidence["ancillary_raw_sha256"]=None
        evidence["raster_base64_sha256"]=_raw_sha(ancillary_raw)
    evidence["sha256"]=_sha(evidence)
    if method=="raster":
        from generic_raster_weighted import check_reopen_size
        check_reopen_size({"grid_raw":grid_raw,"grid_config":grid_config,"checked_binding":checked_binding,
                           "target_raw":target_raw,"allocation_config":allocation_config,"ancillary_raw":ancillary_raw},evidence)
    return {"result":evidence,"evidence_json":_json(evidence),"support_json":grid["support_json"],
            "target_geojson":geo,"csv":csv}

def reopen_workflow(payload,evidence):
    old=_parse(evidence,"Saved workflow evidence",32*1024*1024)
    if old.get("schema")!=SCHEMA or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):
        raise ValueError("Workflow evidence SHA256 mismatch")
    current=run_workflow(**payload)
    if current["result"]["sha256"]!=old["sha256"]:
        raise ValueError("Saved workflow does not match recomputed input bytes, settings or outputs")
    return current
