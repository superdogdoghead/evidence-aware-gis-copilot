"""Evidence-bound validation of additive allocation against held-out observations.
No estimator is fitted or altered. Targets with inadequate source support do not score.
"""
import csv
import hashlib
import io
import math
from collections import Counter
from generic_area_allocation import allocate_area
from generic_grid_allocation_workflow import run_workflow
from generic_ancillary_area import _parse, compare_ancillary
from generic_point_review import _json, _sha, _csv_safe, _number

SCHEMA="allocation-observation-validation/1"
LIMIT=4*1024*1024
MAX_ROWS=10000
CONFIG={"id_kind","target_id_field","observation_id_column","observation_value_column",
        "estimate_unit","observation_unit","estimate_date","observation_date","observation_reference",
        "relationship","minimum_coverage","variant","confirmed"}

def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def _label(value,description,max_length=500):
    if not isinstance(value,str) or not 1<=len(value)<=max_length or value.strip()!=value or any(ord(c)<32 for c in value):
        raise ValueError(f"Provide explicit {description}")
    return value

def _stable_id(value):
    # CSV IDs remain literal strings, not parsed numbers. Convert exact integer
    # GeoJSON IDs explicitly; duplicate normalized IDs are refused, not merged.
    if type(value) is int and abs(value)<=2**53:
        value=str(value)
    return _label(value,"stable target ID",200)

def _observations(raw,id_col,value_col,*,nonnegative=True):
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>LIMIT:
        raise ValueError("Observation CSV must be UTF-8 and at most 4 MiB")
    try:
        table=csv.reader(io.StringIO(raw.removeprefix("\ufeff"),newline=""),strict=True)
        headers=next(table,None)
        if not headers or any(not h or h.strip()!=h for h in headers) or len(set(headers))!=len(headers):
            raise ValueError("CSV headers must be nonempty and unique")
        if id_col==value_col or id_col not in headers or value_col not in headers:
            raise ValueError("Select distinct existing observation ID and numeric value columns")
        i,j=headers.index(id_col),headers.index(value_col)
        values={}
        for index,row in enumerate(table,2):
            if index>MAX_ROWS+1 or len(row)!=len(headers):
                raise ValueError("CSV row count or column count invalid")
            key=_stable_id(row[i])
            if key in values:raise ValueError(f"Duplicate observation ID: {key}")
            cell=row[j].strip()
            if not cell:values[key]=None;continue
            try:value=float(cell)
            except ValueError as exc:raise ValueError(f"Non-numeric observation: {key}") from exc
            if not math.isfinite(value) or (nonnegative and value<0) or abs(value)>2**53:
                raise ValueError(f"Observation must be finite{', nonnegative' if nonnegative else ''} and within exact double integer range: {key}")
            values[key]=value
        if not values:raise ValueError("Observation CSV has no rows")
        return values
    except csv.Error as exc:
        raise ValueError("Invalid observation CSV structure") from exc

def _estimate(mode,payload,expected_sha,variant):
    if not isinstance(expected_sha,str) or len(expected_sha)!=64:raise ValueError("Current allocation SHA is required")
    if mode=="area":
        if variant!="uniform":raise ValueError("Area allocation only has the uniform model")
        result=allocate_area(**payload)
        if result["sha256"]!=expected_sha:raise ValueError("Current allocation fingerprint mismatch")
        return result,result["sha256"],None
    if mode=="grid":
        workflow=run_workflow(**payload)["result"]
        if workflow["sha256"]!=expected_sha:raise ValueError("Current grid allocation chain fingerprint mismatch")
        if variant not in ("uniform","auxiliary") or variant=="auxiliary" and workflow["allocation_config"]["method"] not in ("auxiliary","raster"):
            raise ValueError("Selected model is not in the current workflow")
        return workflow["downstream_result"],workflow["downstream_sha256"],workflow["allocation_config"]["unit"]
    if mode in ("weighted","raster"):
        if variant not in ("uniform","auxiliary"):raise ValueError("Choose one model or paired comparison")
        if mode=="raster":
            from generic_raster_weighted import compare_raster
            result=compare_raster(**payload)
        else:result=compare_ancillary(**payload)
        if result["sha256"]!=expected_sha:raise ValueError("Current auxiliary allocation fingerprint mismatch")
        return result,result["sha256"],result["metadata"]["value_unit"]
    raise ValueError("Only current area, grid or auxiliary allocation can be validated")

def _metrics(rows):
    scored=[r for r in rows if r["status"]=="scored"]
    abs_errors=[r["absolute_error"] for r in scored]
    errors=[r["signed_error"] for r in scored]
    rel=[r["relative_absolute_error"] for r in scored if r["relative_absolute_error"] is not None]
    n=len(errors)
    if n:
        scale=max(abs_errors)
        rmse=scale*math.sqrt(math.fsum((e/scale)**2 for e in errors)/n) if scale else 0.0
        mae=math.fsum(e/n for e in abs_errors)
        bias=math.fsum(e/n for e in errors)
        if not all(map(math.isfinite,(rmse,mae,bias))):raise ValueError("Metric magnitude is not finite")
    else:rmse=mae=bias=None
    mean_rel=math.fsum(e/len(rel) for e in rel) if rel else None
    if mean_rel is not None and not math.isfinite(mean_rel):raise ValueError("Relative error magnitude is not finite")
    return {"scored":n,"mae":mae,"rmse":rmse,"bias":bias,"mean_absolute_relative_error":mean_rel,
            "max_absolute_relative_error":max(rel,default=None),"relative_count":len(rel),
            "zero_observation_count":n-len(rel)}

def validate(mode,payload,expected_sha,observation_raw,config):
    if isinstance(config,dict) and config.get("variant")=="both":
        from generic_paired_method_validation import compare_paired
        return compare_paired(mode,payload,expected_sha,observation_raw,config)
    if not isinstance(config,dict) or set(config)!=CONFIG or config["confirmed"] is not True:
        raise ValueError("Confirm the target ID, observation meaning, date, units and source before validation")
    for k in ("estimate_unit","observation_unit","estimate_date","observation_date",
              "observation_reference","observation_id_column","observation_value_column"):
        _label(config[k],k.replace("_"," "),500 if k=="observation_reference" else 120)
    if config["estimate_unit"]!=config["observation_unit"]:raise ValueError("Unit mismatch: explicitly use the same unit, no automatic conversion")
    if config["estimate_date"]!=config["observation_date"]:raise ValueError("Date/time basis mismatch")
    if config["relationship"] not in ("independent","same_source","unknown"):
        raise ValueError("Declare the observation relationship to estimation/calibration data")
    minimum=config["minimum_coverage"]
    if not _number(minimum) or not 0<minimum<=1:raise ValueError("Coverage threshold must be greater than 0 and at most 1")
    if config["id_kind"]=="property":_label(config["target_id_field"],"target property",200)
    elif config["id_kind"]=="feature_id":
        if config["target_id_field"] is not None:raise ValueError("Feature ID requires no property name")
    else:raise ValueError("Choose original feature ID or explicit target ID property; row order is not identity")
    observed=_observations(observation_raw,config["observation_id_column"],config["observation_value_column"])
    predicted,downstream,known_unit=_estimate(mode,payload,expected_sha,config["variant"])
    if known_unit is not None and config["estimate_unit"]!=known_unit:raise ValueError("Unit differs from the checked grid allocation")
    targets=predicted["targets"]
    if not targets or len(targets)>MAX_ROWS:raise ValueError("Validation needs 1–10,000 targets; subset larger studies")
    ids=set();rows=[]
    for target in targets:
        key=_stable_id(target["source_id"] if config["id_kind"]=="feature_id" else target["properties"].get(config["target_id_field"]))
        if key in ids:raise ValueError(f"Duplicate target ID: {key}")
        ids.add(key)
        coverage=target["coverage_fraction"]
        support=target["edge_count"]>0
        estimate=(target["ancillary_estimate"] if config["variant"]=="auxiliary" else target["allocated"]) if support else None
        actual=observed.get(key)
        full=abs(target["area_m2"]-target["intersection_area_m2"])<=target["area_tolerance_m2"]
        coverage_pass=full if minimum==1 else coverage>=minimum
        reason="scored" if support and coverage_pass and actual is not None else "no_source_support" if not support else "below_coverage" if not coverage_pass else "missing_observation"
        err=estimate-actual if reason=="scored" else None
        if err is not None and not math.isfinite(err):raise ValueError("Non-finite signed error")
        relative=abs(err)/actual if err is not None and actual>0 else None
        if relative is not None and not math.isfinite(relative):raise ValueError("Non-finite relative error")
        rows.append({"target_key":target["target_key"],"stable_id":key,"geometry":target["geometry"],
                     "coverage_fraction":coverage,"coverage_pass":coverage_pass,"source_supported":support,
                     "observation_present":key in observed,"observed":actual,"estimate":estimate,"status":reason,
                     "signed_error":err,"absolute_error":abs(err) if err is not None else None,
                     "relative_absolute_error":relative})
    unmatched=[{"stable_id":key,"observed":observed[key],"status":"unmatched_observation_id"} for key in sorted(set(observed)-ids)]
    counts=Counter(r["status"] for r in rows)
    result={"schema":SCHEMA,"config":config,"allocation_mode":mode,"allocation_sha256":expected_sha,
            "downstream_sha256":downstream,"allocation_payload_canonical_sha256":_sha(payload),
            "observation_raw_sha256":_hash(observation_raw),"area_crs":predicted["metadata"]["area_crs"],
            "counts":{"targets":len(rows),"observation_rows":len(observed),"matched_id":sum(r["observation_present"] for r in rows),
                      "missing_observation_any":sum(r["observed"] is None for r in rows),"unmatched_observation":len(unmatched),
                      **{k:counts[k] for k in ("scored","no_source_support","below_coverage","missing_observation")}},
            "metrics":_metrics(rows),"rows":rows,"unmatched_observations":unmatched,
            "limitations":["Metrics summarize only scored targets above the declared coverage threshold and with observations; all skipped/unmatched rows are reported.",
                           "Signed error = estimate − observation. Relative absolute error uses positive observations only. Zero observations remain in absolute metrics.",
                           "Observation relationship is a user declaration, not independent source authentication. Same-source or unknown samples do not demonstrate external generalization.",
                           "Partial-coverage estimates describe supported contributions, not necessarily whole-zone totals; default threshold requires full geometric source coverage.",
                           "Evidence hashes verify reproducibility, not data authenticity. Keep original input files and CSV. No model fitting or automatic validation of date, units or truth."]}
    result["sha256"]=_sha(result)
    return export_validation(result)

def export_validation(result):
    fields=["validation_sha256","target_key","stable_id","status","coverage_fraction","source_supported",
            "observation_present","estimate","observed","signed_error","absolute_error","relative_absolute_error"]
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for row in result["rows"]+result["unmatched_observations"]:
        writer.writerow({k:_csv_safe(result["sha256"] if k=="validation_sha256" else row.get(k)) for k in fields})
    features=[{"type":"Feature","id":r["target_key"],"geometry":r["geometry"],"properties":{
        **{k:r[k] for k in fields if k!="validation_sha256"},"validation_sha256":result["sha256"]}} for r in result["rows"]]
    return {"result":result,"evidence_json":_json(result),"csv":stream.getvalue(),
            "geojson":_json({"type":"FeatureCollection","features":features})}

def reopen_validation(request,evidence):
    if not isinstance(evidence,str) or len(evidence.encode("utf-8"))>20*1024*1024:
        raise ValueError("Saved validation evidence exceeds size limit")
    old=_parse(evidence,"Saved validation evidence",20*1024*1024)
    if not isinstance(old,dict):raise ValueError("Expected saved validation evidence object")
    if old.get("schema") not in (SCHEMA,"paired-allocation-observation-validation/1") or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):
        raise ValueError("Saved validation seal mismatch")
    current=validate(**request)
    if current["result"]["sha256"]!=old["sha256"]:raise ValueError("Saved validation differs from current allocation, observations or settings")
    return current
