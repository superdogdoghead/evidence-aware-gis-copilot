"""Portable point/area review manifests. No raw source data or result is embedded.

The seal detects corruption, not authenticity. A manifest is bound to the exact
browser-normalized source collections and original analysis configuration by
recomputation; file-byte fingerprints are intentionally not claimed.
"""
from copy import deepcopy
import re
import unicodedata
from generic_point_review import analyze_points, export_point_csv, _json, _sha, _number
from generic_area_allocation import allocate_area, export_area_csv
from transport import decode

SCHEMA="gis-review-project/1"
MAX_PROJECT_BYTES=2*1024*1024
MAX_PAYLOAD_BYTES=32*1024*1024
MAX_NOTES_BYTES=1024*1024
MAX_NOTE_BYTES=8192
MAX_NOTES=50_000
COLLECTIONS={"point":("point_collection","polygon_collection"),"area":("source_collection","target_collection")}
CONFIG={"point":{"point_crs","polygon_crs","radius_m","point_semantics"},"area":{"source_crs","target_crs","field","semantics"}}
FILTERS={"point":{"all","good","review","unmatched","invalid"},"area":{"all","residual","full"}}
MANIFEST_KEYS={"schema","mode","source_mode","names","config","audit_sha256","source_summary","review_notes","ui","sha256"}
SAVE_KEYS={"mode","payload","audit_sha256","review_notes","source_mode","names","ui"}
REOPEN_KEYS={"mode","payload","project"}
SHA_RE=re.compile(r"[a-f0-9]{64}\Z")


def _object(value, keys, label):
    if type(value) is not dict or set(value)!=set(keys):
        raise ValueError(f"Invalid {label} fields")
    return value


def _bytes(value,label):
    try:
        return value.encode("utf8")
    except (UnicodeError,AttributeError) as exc:
        raise ValueError(f"Invalid UTF-8 {label}") from exc


def _canonical(value,label):
    try:
        return _json(value)
    except (TypeError,ValueError,RecursionError) as exc:
        raise ValueError(f"Invalid JSON {label}") from exc


def _mode(mode):
    if not isinstance(mode,str) or mode not in COLLECTIONS:
        raise ValueError("Project mode must be point or area")
    return mode


def _fingerprint(value,label):
    if not isinstance(value,str) or not SHA_RE.fullmatch(value):
        raise ValueError(f"Invalid {label} SHA256")
    return value


def _has_control(value):
    return any(unicodedata.category(c) in {"Cc","Cf","Cs"} for c in value)


def _short_text(value,label,limit=4096):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or _has_control(value) or len(_bytes(value,label))>limit:
        raise ValueError(f"Invalid {label}")
    return value


def _names(value):
    _object(value,{"primary","comparison"},"source names")
    result={}
    for key,name in value.items():
        _short_text(name,"source basename",255)
        if name in {".",".."} or any(c in name for c in '/\\:<>"|?*') or name.endswith('.'):
            raise ValueError("Source names must be safe basenames, never paths")
        result[key]=name
    return result


def _config(mode,config):
    value=_object(config,CONFIG[mode],"analysis configuration")
    for key in ("point_crs","polygon_crs") if mode=="point" else ("source_crs","target_crs"):
        if value[key] is not None:_short_text(value[key],"CRS override")
    if mode=="point":
        if not _number(value["radius_m"]) or not 0<=value["radius_m"]<=50_000:
            raise ValueError("Invalid candidate radius")
        if value["point_semantics"] not in ("observation","representative"):
            raise ValueError("Invalid point semantics")
    else:
        _short_text(value["field"],"source additive field",1024)
        if value["semantics"]!="additive_total":raise ValueError("Explicit additive-total semantics required")
    return deepcopy(value)


def _payload(mode,value):
    _object(value,set(COLLECTIONS[mode])|CONFIG[mode],"analysis payload")
    if len(_bytes(_canonical(value,"analysis payload"),"analysis payload"))>MAX_PAYLOAD_BYTES:
        raise ValueError("Analysis payload exceeds 32 MiB")
    config=_config(mode,{key:value[key] for key in CONFIG[mode]})
    # The original algorithms validate the full collections/CRS and calculate
    # exactly the same audit fingerprints as their existing run endpoints.
    return config


def synthetic_payload(mode):
    """The versioned built-in browser example; identical JSON-normalized values."""
    _mode(mode)
    def fc(features):return {"type":"FeatureCollection","features":features}
    def feature(id,geometry,properties):return {"type":"Feature","id":id,"geometry":geometry,"properties":properties}
    if mode=="point":
        def poly(x,y):return {"type":"Polygon","coordinates":[[[x,y],[x+.001,y],[x+.001,y+.001],[x,y+.001],[x,y]]]}
        p=[feature(id,{"type":"Point","coordinates":[-74+x,40.68+y]},{"example":"synthetic"}) for id,x,y in
           [("inside",.0003,.0004),("boundary",0,.0005),("overlap",.0008,.0006),("near",.0019,.0005),("outside",.004,.003),("second",.0003,.0007)]]
        g=[feature("A",poly(-74,40.68),{"example":"synthetic"}),feature("B",poly(-73.9993,40.6802),{"example":"synthetic"})]
        return {"point_collection":fc(p),"polygon_collection":fc(g),"point_crs":"EPSG:4326","polygon_crs":"EPSG:4326","radius_m":50,"point_semantics":"observation"}
    def rect(id,x,y,w,h,properties=None):
        return feature(id,{"type":"Polygon","coordinates":[[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]]]},properties or {})
    return {"source_collection":fc([rect("S1",0,0,100,100,{"population":100}),rect("S2",100,0,100,100,{"population":60}),rect("S3",300,0,100,100,{"population":0})]),
            "target_collection":fc([rect("T1",0,0,50,100),rect("T2",50,0,100,100)]),
            "source_crs":"EPSG:6933","target_crs":"EPSG:6933","field":"population","semantics":"additive_total"}


def _source_mode(mode,source_mode,payload):
    if source_mode not in ("imported","synthetic"):
        raise ValueError("Invalid project source mode")
    if source_mode=="synthetic" and _canonical(payload,"synthetic payload")!=_canonical(synthetic_payload(mode),"built-in synthetic payload"):
        raise ValueError("Synthetic project payload is not the exact built-in example")
    return source_mode


def _run(mode,payload):
    try:
        result=analyze_points(**payload) if mode=="point" else allocate_area(**payload)
    except (TypeError,KeyError,OverflowError,RecursionError) as exc:
        raise ValueError("Invalid analysis payload") from exc
    return result


def _summary(mode,result):
    c=result["counts"];m=result["metadata"]
    if mode=="point":
        return {"primary":{"sha256":m["point_source_sha256"],"crs":m["point_crs"],"feature_count":c["points_total"]},
                "comparison":{"sha256":m["polygon_source_sha256"],"crs":m["polygon_crs"],"feature_count":c["polygons_total"]}}
    return {"primary":{"sha256":m["source_sha256"],"crs":m["source_crs"],"feature_count":c["sources_total"]},
            "comparison":{"sha256":m["target_sha256"],"crs":m["target_crs"],"feature_count":c["targets_total"]}}


def _keys(mode,result):
    if mode=="point":return {c["point_key"]:c for c in result["cases"]},{p["polygon_key"] for p in result["polygons"]}
    return {s["source_key"]:s for s in result["sources"]},{t["target_key"] for t in result["targets"]}


def _visible(mode,row,filter_name):
    if filter_name=="all":return True
    if mode=="area":return (float(row["coverage_fraction"])<1-1e-8)==(filter_name=="residual")
    status=row["status"]
    group="good" if status=="interior_unique" else "unmatched" if status=="no_candidate" else "invalid" if status in {"invalid","invalid_point"} else "review"
    return filter_name==group


def _notes(notes,primary):
    if type(notes) is not dict or len(notes)>MAX_NOTES:
        raise ValueError("Review notes must be an object with at most 50,000 entries")
    total=0
    for key,note in notes.items():
        if key not in primary or not isinstance(note,str):
            raise ValueError("Review note must be text for an existing primary case key")
        size=len(_bytes(note,"review note"));total+=size
        if size>MAX_NOTE_BYTES:raise ValueError("Review note exceeds 8192 UTF-8 bytes")
        if total>MAX_NOTES_BYTES:raise ValueError("Total review notes exceed 1 MiB")
    return deepcopy(notes)


def _ui(mode,ui,primary,secondary):
    _object(ui,{"filter","selected","secondary"},"review view")
    filt=ui["filter"]
    if not isinstance(filt,str) or filt not in FILTERS[mode]:raise ValueError("Invalid review filter")
    selected=ui["selected"]
    if selected is not None:
        if not isinstance(selected,str) or selected not in primary or not _visible(mode,primary[selected],filt):
            raise ValueError("Selected primary case is not present under the current review filter")
    second=ui["secondary"]
    if second is not None and (not isinstance(second,str) or second not in secondary):
        raise ValueError("Selected secondary case is not present in the current result")
    return deepcopy(ui)


def _checked_audit(mode,payload,expected):
    _fingerprint(expected,"audit")
    result=_run(mode,payload)
    if result["sha256"]!=expected:raise ValueError("Analysis SHA256 mismatch: original sources/configuration do not reproduce the saved audit")
    return result


def save_review_project(value):
    _object(value,SAVE_KEYS,"save request")
    mode=_mode(value["mode"]);payload=value["payload"];config=_payload(mode,payload)
    source_mode=_source_mode(mode,value["source_mode"],payload);names=_names(value["names"])
    result=_checked_audit(mode,payload,value["audit_sha256"])
    primary,secondary=_keys(mode,result)
    manifest={"schema":SCHEMA,"mode":mode,"source_mode":source_mode,"names":names,"config":config,
              "audit_sha256":result["sha256"],"source_summary":_summary(mode,result),
              "review_notes":_notes(value["review_notes"],primary),"ui":_ui(mode,value["ui"],primary,secondary)}
    manifest["sha256"]=_sha(manifest)
    raw=_canonical(manifest,"project manifest")
    if len(_bytes(raw,"project manifest"))>MAX_PROJECT_BYTES:raise ValueError("Project manifest exceeds 2 MiB")
    return {"project":manifest,"project_json":raw}


def _parse_project(raw):
    if not isinstance(raw,str):raise ValueError("Saved project must be original UTF-8 JSON text")
    encoded=_bytes(raw,"project manifest")
    if not encoded or len(encoded)>MAX_PROJECT_BYTES:raise ValueError("Project manifest must be at most 2 MiB")
    if raw.startswith('\ufeff'):raise ValueError("Project manifest must be UTF-8 JSON without a BOM")
    try:manifest=decode(encoded)
    except (TypeError,ValueError,RecursionError) as exc:raise ValueError(f"Invalid project JSON: {exc}") from exc
    _object(manifest,MANIFEST_KEYS,"project manifest")
    if manifest["schema"]!=SCHEMA:raise ValueError("Unsupported review project schema")
    _fingerprint(manifest["sha256"],"project seal")
    if _sha({k:v for k,v in manifest.items() if k!="sha256"})!=manifest["sha256"]:
        raise ValueError("Project SHA256 seal mismatch; manifest may be corrupted or edited")
    return manifest


def reopen_review_project(value):
    _object(value,REOPEN_KEYS,"reopen request")
    mode=_mode(value["mode"]);manifest=_parse_project(value["project"])
    if manifest["mode"]!=mode:raise ValueError("Project mode does not match this review workflow")
    payload=value["payload"];config=_payload(mode,payload)
    if _canonical(_config(mode,manifest["config"]),"saved configuration")!=_canonical(config,"current configuration"):
        raise ValueError("Project configuration does not match the original run; restore saved configuration")
    _source_mode(mode,manifest["source_mode"],payload);_names(manifest["names"])
    result=_checked_audit(mode,payload,manifest["audit_sha256"])
    if _canonical(manifest["source_summary"],"saved source summary")!=_canonical(_summary(mode,result),"recomputed source summary"):
        raise ValueError("Saved project source summary does not match recomputed sources")
    primary,secondary=_keys(mode,result)
    _notes(manifest["review_notes"],primary);_ui(mode,manifest["ui"],primary,secondary)
    csv=export_point_csv(result) if mode=="point" else export_area_csv(result)
    return {"result":result,"csv":csv,"project":manifest}
