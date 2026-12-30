"""Read-only import diagnosis, reusing the point/polygon and project contracts.

No edits or guessed CRS/units, no raw coordinates/IDs in the response.
The browser's original bytes remain the only input to child analyses.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import math
from pyproj.exceptions import ProjError
from engine import present_status
from generic_guided_preflight import _decode_file, _role, MAX_NAME_BYTES
from generic_point_review import _crs, _features, _local_crs
from generic_metrics import UNITS
from project_workbench import safe_name

FIELDS_LIMIT = 60
MAX_FIELD_NAMES = 300
UNIT_NAMES = {u.lower(): u for u in UNITS}


def _safe_key(k):
    return (len(k.encode("utf8", errors="replace")) <= MAX_NAME_BYTES
            and not any(ord(c) < 32 or 127 <= ord(c) < 160 or 0xD800 <= ord(c) <= 0xDFFF for c in k))


def _field_health(features):
    counts = defaultdict(Counter)
    for f in features:
        props = f.get("properties") if isinstance(f, dict) else None
        if not isinstance(props, dict):
            continue
        for key, value in props.items():
            if key not in counts and len(counts)>=MAX_FIELD_NAMES:
                raise ValueError("Health check supports at most 300 distinct field names; subset columns before checking.")
            state = present_status(props,key)
            counts[key][state] += 1
            if state == "present":
                counts[key]["numeric" if type(value) in (int,float) else "nested" if type(value) in (dict,list) else "scalar"] += 1
    n=len(features)
    for c in counts.values():
        c["absent"]=n-sum(c[k] for k in ("null","blank","present"))
    names=sorted((k for k in counts if _safe_key(k)),key=lambda k:(-sum(counts[k][s] for s in ("absent","null","blank")),k))
    records=[]
    for name in names[:FIELDS_LIMIT]:
        c=counts[name]
        stem, sep, suffix=name.rpartition("_")
        unit=UNIT_NAMES.get(suffix.lower()) if sep and stem else None
        records.append(dict(name=name,absent=c["absent"],null=c["null"],blank=c["blank"],present=c["present"],
                            numeric=c["numeric"],nested=c["nested"],unit_hint=unit,
                            hint_stem=stem if unit else None,hint_dimension=UNITS[unit][0] if unit else None))
    return records,len(counts),sum(1 for c in counts.values() if sum(c[s] for s in ("absent","null","blank"))), sum(1 for c in counts.values() if c["numeric"])


def _identifier(features, field):
    """Check only the user-declared property or literal top-level Feature.id."""
    values=Counter();missing=invalid=0
    for f in features:
        if not isinstance(f,dict): value=None
        elif field is None:value=f.get("id")
        else:
            p=f.get("properties")
            value=p.get(field) if isinstance(p,dict) else None
        if value is None or (isinstance(value,str) and not value.strip()):missing+=1
        elif isinstance(value,str):values[("text",value)]+=1
        elif type(value) in (int,float) and (type(value) is int or value.is_integer()) and abs(value)<=2**53-1:
            values[("integer",int(value))]+=1
        else:invalid+=1
    return dict(field=field,missing=missing,invalid=invalid,duplicate_rows=sum(n for n in values.values() if n>1),distinct=len(values))


def inspect_health(value):
    if (type(value) is not dict or set(value) not in ({"name","text"},{"name","text","id_field"})
            or not safe_name(value.get("name"))):
        raise ValueError("Choose a local Point or Polygon GeoJSON FeatureCollection (.geojson or .json)")
    identity_field=value.get("id_field")
    if identity_field is not None and (not isinstance(identity_field,str) or not _safe_key(identity_field)):
        raise ValueError("Choose an existing stable-ID property")
    raw=value["text"]
    if not isinstance(raw,str):raise ValueError("Expected original UTF-8 text")
    collection,size=_decode_file(raw,0)
    features=collection["features"]
    digest=sha256(raw.encode("utf8")).hexdigest()
    field_rows,field_total,missing_fields,numeric_fields=_field_health(features)
    if identity_field is not None and identity_field not in {f["name"] for f in field_rows}:
        raise ValueError("Choose a visible existing stable-ID property")
    ids=_identifier(features,identity_field)
    issues=[]
    def issue(level,code,count=None):
        row={"level":level,"code":code}
        if count is not None:row["count"]=count
        issues.append(row)
    result=dict(name=value["name"],sha256=digest,size=size,features=len(features),role=None,crs=None,
                crs_source=None,crs_kind=None,axis_units=[],valid=None,invalid=None,invalid_reasons={},
                field_total=field_total,fields=field_rows,field_truncated=field_total>len(field_rows),
                missing_fields=missing_fields,ids=ids,duplicate_geometry=None,bounds=None,issues=issues,source=None)
    if ids["missing"]:issue("confirm","missing_ids",ids["missing"])
    if ids["invalid"]:issue("confirm","invalid_ids",ids["invalid"])
    if ids["duplicate_rows"]:issue("confirm","duplicate_ids",ids["duplicate_rows"])
    if missing_fields:issue("confirm","missing_values",missing_fields)
    if numeric_fields:issue("confirm","numeric_units",numeric_fields)
    if result["field_truncated"]:issue("info","field_limit")
    try:
        role,types=_role(collection,0)
        result["role"]=role
    except ValueError:
        issue("block","unsupported_geometry")
        return result
    try:
        crs,crs_source=_crs(collection,None)
    except (ValueError,TypeError,ProjError):
        issue("block","crs_unresolved")
        return result
    result.update(crs=crs.to_string(),crs_source=crs_source,crs_kind="geographic" if crs.is_geographic else "projected",
                  axis_units=[axis.unit_name for axis in crs.axis_info])
    if crs_source=="geojson_wgs84_default":issue("confirm","crs_default")
    if crs.is_geographic:issue("info","angular_units")
    elif any(not math.isclose(a.unit_conversion_factor,1.0,rel_tol=1e-12) for a in crs.axis_info):
        issue("confirm","nonmetre_axes")
    try:
        rows,native,wgs=_features(collection,role,crs)
    except (ValueError,TypeError,ProjError,OverflowError,RecursionError):
        issue("block","geometry_unresolved")
        return result
    reasons=Counter(row["invalid_reason"] for row in rows if row["status"]=="invalid")
    valid=len(rows)-sum(reasons.values())
    result.update(valid=valid,invalid=len(rows)-valid,invalid_reasons=dict(sorted(reasons.items())),
                  duplicate_geometry=sum(row["duplicate_geometry"] for row in rows))
    if reasons:issue("block" if not valid else "confirm","invalid_geometry",sum(reasons.values()))
    if reasons.get("invalid_geographic_geometry"):issue("confirm","coordinate_range",reasons["invalid_geographic_geometry"])
    if result["duplicate_geometry"]:issue("confirm","duplicate_geometry",result["duplicate_geometry"])
    if not valid:
        if not reasons:issue("block","no_valid")
        return result
    bounds=[g.bounds for g in wgs.values()]
    result["bounds"]=[min(b[0] for b in bounds),min(b[1] for b in bounds),max(b[2] for b in bounds),max(b[3] for b in bounds)]
    try:_local_crs(list(wgs.values()))
    except (ValueError,ProjError):issue("confirm","extent_limit")
    issue("info","bounds_only")
    # Keep the existing project manifest contract EXACTLY unchanged. The health
    # diagnostic is transient; it never becomes a source or a research result.
    result["source"]=dict(name=value["name"],sha256=digest,size=size,role=role,layer="Features",crs=result["crs"],
                          crs_source=crs_source,features=len(rows),valid=valid,invalid=len(rows)-valid)
    return result
