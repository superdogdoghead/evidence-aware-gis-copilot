"""Connected same-source controlled experiment from verified fine publication.

Use published cells solely as a controlled coarse-to-fine redistribution test.
Coarse official counts are never fed into the model. No predictions for absent cells.
"""
import csv, io, json
from collections import defaultdict
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from generic_grid_support import reconstruct_grid
from generic_grid_allocation_workflow import grid_binding
from generic_grid_cross_scale import reconcile,export,_parse,SCHEMA
from generic_observation_validation import validate,_hash
from generic_raster_weighted import compare_raster
from generic_point_review import _json,_sha

FIELDS={"fine_raw","fine_config","fine_binding","coarse_raw","coarse_config","agreement"}
WEIGHT={"raster_crs","band","weight_mode","weight_unit","metadata_reference","not_fitted","confirmed"}

def controlled_sources(reconciliation):
    if not isinstance(reconciliation,dict) or set(reconciliation)!=FIELDS:
        raise ValueError("Current fine/coarse original declarations required; imported pair not accepted in connected experiment")
    audited=reconcile(**reconciliation)["result"]
    fine=reconstruct_grid(reconciliation["fine_raw"],reconciliation["fine_config"])
    if grid_binding(fine)!=reconciliation["fine_binding"]:raise ValueError("Checked grid binding mismatch")
    doc=json.loads(fine["support_json"])
    if len(doc["features"])>500:raise ValueError("Controlled experiment supports at most 500 numeric published target cells; scope smaller")
    byid={c["stable_id"]:c for c in audited["cells"] if c["published_value"] is not None}
    geoms=defaultdict(list);targets=[]
    obs=io.StringIO(newline="");writer=csv.writer(obs);writer.writerow(["id","observed"])
    for f in doc["features"]:
        ident=f["id"];cell=byid[ident]
        if ident.startswith(("=","+","-","@")):
            raise ValueError("Formula-like IDs cannot be exported as reusable raw observation CSV; explicitly create safe stable IDs first")
        geoms[cell["coarse_key"]].append(shape(f["geometry"]))
        # No observed values or original numeric properties in allocation targets.
        targets.append({"type":"Feature","id":ident,"geometry":f["geometry"],"properties":{"coarse_key":cell["coarse_key"]}})
        writer.writerow([ident,cell["published_value"]])
    sources=[]
    for group in audited["groups"]:
        key=group["coarse_key"]
        if not geoms[key]:continue
        union=unary_union(geoms[key])
        if union.is_empty or not union.is_valid or union.geom_type not in ("Polygon","MultiPolygon"):
            raise ValueError("Published support union invalid")
        sources.append({"type":"Feature","id":key,"geometry":mapping(union),
                        "properties":{"published_fine_total":group["fine_published_total"]}})
    if not sources:raise ValueError("No published coarse-group source support")
    crs=doc["crs"]
    return audited,_json({"type":"FeatureCollection","crs":crs,"features":sources}),_json({"type":"FeatureCollection","crs":crs,"features":targets}),obs.getvalue()

def run_controlled(reconciliation,raster_base64,raster_config):
    if not isinstance(raster_config,dict) or set(raster_config)!=WEIGHT or raster_config["confirmed"] is not True or raster_config["not_fitted"] is not True:
        raise ValueError("Confirm native raster weight metadata and no tuning/fitting using held-out fine values")
    audited,source,target,observed=controlled_sources(reconciliation)
    agreement=audited["agreement"];crs=audited["native_crs"]
    config={"source_crs":crs,"target_crs":crs,"raster_crs":raster_config["raster_crs"],"field":"published_fine_total","semantics":"additive_total","value_unit":agreement["unit"],"band":raster_config["band"],"weight_mode":raster_config["weight_mode"],"weight_unit":raster_config["weight_unit"],"metadata_reference":raster_config["metadata_reference"],"confirmed":True}
    allocation_payload={"source_raw":source,"target_raw":target,"raster_base64":raster_base64,"config":config}
    allocation=compare_raster(**allocation_payload)
    obs_config={"id_kind":"feature_id","target_id_field":None,"observation_id_column":"id","observation_value_column":"observed",
                "estimate_unit":agreement["unit"],"observation_unit":agreement["unit"],"estimate_date":agreement["date"],"observation_date":agreement["date"],
                "observation_reference":"Same-source published fine values; coarse source totals are sums of these values on union of published fine support only. No independent truth or missing-cell predictions.",
                "relationship":"same_source","minimum_coverage":1,"variant":"both","confirmed":True}
    pair=validate("raster",allocation_payload,allocation["sha256"],observed,obs_config)
    # Existing cross-scale evidence checks exact bound target geometry, observations and shared sample.
    checked=reconcile(**reconciliation,paired_evidence=pair["evidence_json"],target_raw=target)
    result=checked["result"];result.pop("sha256")
    ajson=_json(allocation);pjson=pair["evidence_json"]
    result["controlled_benchmark"]={"mode":"same_source_controlled_published_support","raster_config":raster_config,
      "raster_raw_sha256":allocation["metadata"]["raster_raw_sha256"],"allocation_sha256":allocation["sha256"],
      "derived_source_sha256":_hash(source),"derived_target_sha256":_hash(target),"derived_observation_sha256":_hash(observed),
      "paired_validation_sha256":pair["result"]["sha256"],"pair_sample_sha256":pair["result"]["pair_sample_sha256"],
      "artifact_sha256":{"allocation_json":_hash(ajson),"paired_json":_hash(pjson),"source_geojson":_hash(source),"target_geojson":_hash(target),"observation_csv":_hash(observed)},
      "balance":pair["result"]["balance"],
      "limitations":["Source total from published fine values on union of published fine geometry per coarse group; official coarse values used only for reconciliation.",
        "Same-source redistribution experiment is about spatial configuration on published support, not independent validation or prediction of unreported cells.",
        "Weight provenance and lack of fitting are user declarations, not authenticated. Geometry and all numeric outputs are recomputed by existing engines on each run."]}
    result["limitations"]=[s for s in result["limitations"] if not s.startswith("Pair evidence is an imported")]+["Controlled paired allocation and errors are recomputed now from original checked CSV and native TIFF; no manual intermediate import."]
    result["sha256"]=_sha(result)
    out=export(result)
    out.update({"allocation_json":ajson,"paired_json":pjson,"source_geojson":source,"target_geojson":target,"observation_csv":observed})
    # Ensure saved evidence plus current inputs can be submitted again to the bounded local endpoint.
    reopen_body={"payload":{"reconciliation":reconciliation,"raster_base64":raster_base64,"raster_config":raster_config},"evidence":out["evidence_json"]}
    if len(out["evidence_json"].encode("utf-8"))>20*1024*1024 or len(_json(reopen_body).encode("utf-8"))>32*1024*1024:
        raise ValueError("Connected evidence cannot fit reopen request; subset study")
    return out

def reopen_controlled(payload,evidence):
    old=_parse(evidence,"Saved controlled reconciliation")
    if old.get("schema")!=SCHEMA or not old.get("controlled_benchmark") or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):
        raise ValueError("Saved controlled evidence schema or seal mismatch")
    current=run_controlled(**payload)
    if current["result"]["sha256"]!=old["sha256"]:
        raise ValueError("Saved controlled evidence differs from current original inputs, scope or weights")
    return current
