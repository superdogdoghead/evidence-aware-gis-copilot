"""Paired, reproducible comparison on a single bound two-model allocation.
Each model's availability is reported but metrics use only the common valid sample.
"""
import csv
import io
import math
from collections import Counter
from generic_ancillary_area import compare_ancillary
from generic_grid_allocation_workflow import run_workflow
from generic_observation_validation import CONFIG,MAX_ROWS,_label,_stable_id,_observations,_hash,_metrics
from generic_point_review import _json,_sha,_csv_safe,_number

SCHEMA="paired-allocation-observation-validation/1"
VARIANTS=("uniform","auxiliary")

def _validate_config(config,observation_raw):
    if not isinstance(config,dict) or set(config)!=CONFIG or config["confirmed"] is not True or config["variant"]!="both":
        raise ValueError("Confirm the common target, units, time and model comparison")
    for k in ("estimate_unit","estimate_date"):
        _label(config[k],k.replace("_"," "),120)
    minimum=config["minimum_coverage"]
    if not _number(minimum) or not 0<minimum<=1:
        raise ValueError("Coverage threshold must be greater than 0 and at most 1")
    if config["id_kind"]=="property":
        _label(config["target_id_field"],"target property",200)
    elif config["id_kind"]!="feature_id" or config["target_id_field"] is not None:
        raise ValueError("Choose original feature ID or explicit target ID property; row order is not identity")
    if observation_raw is None:
        if config["relationship"]!="not_provided" or any(config[k]!="" for k in ("observation_unit","observation_date","observation_reference","observation_id_column","observation_value_column")):
            raise ValueError("No-observations comparison must explicitly omit observation declarations")
        return {}
    for k in ("observation_unit","observation_date","observation_reference","observation_id_column","observation_value_column"):
        _label(config[k],k.replace("_"," "),500 if k=="observation_reference" else 120)
    if config["estimate_unit"]!=config["observation_unit"]:raise ValueError("Unit mismatch: explicitly use the same unit, no automatic conversion")
    if config["estimate_date"]!=config["observation_date"]:raise ValueError("Date/time basis mismatch")
    if config["relationship"] not in ("independent","same_source","unknown"):
        raise ValueError("Declare the observation relationship to estimation/calibration data")
    return _observations(observation_raw,config["observation_id_column"],config["observation_value_column"])

def _bound_pair(mode,payload,expected_sha):
    if not isinstance(expected_sha,str) or len(expected_sha)!=64:raise ValueError("Current allocation SHA is required")
    if mode=="grid":
        workflow=run_workflow(**payload)["result"]
        if workflow["sha256"]!=expected_sha:raise ValueError("Current grid allocation chain fingerprint mismatch")
        if workflow["allocation_config"]["method"] not in ("auxiliary","raster"):raise ValueError("Both models require a current auxiliary grid allocation")
        return workflow["downstream_result"]
    elif mode in ("weighted","raster"):
        if mode=="raster":
            from generic_raster_weighted import compare_raster
            result=compare_raster(**payload)
        else:result=compare_ancillary(**payload)
        if result["sha256"]!=expected_sha:raise ValueError("Current auxiliary allocation fingerprint mismatch")
        return result
    raise ValueError("Both models require checked auxiliary grid or standalone weighted allocation")

def _error(est,actual):
    signed=est-actual;relative=abs(signed)/actual if actual>0 else None
    if not math.isfinite(signed) or relative is not None and not math.isfinite(relative):raise ValueError("Non-finite error")
    return {"signed_error":signed,"absolute_error":abs(signed),"relative_absolute_error":relative}

def _pair_rows(targets,observed,config,has_observations):
    if not targets or len(targets)>MAX_ROWS:raise ValueError("Comparison needs 1–10,000 targets; subset larger studies")
    ids=set();rows=[];minimum=config["minimum_coverage"]
    for target in targets:
        key=_stable_id(target["source_id"] if config["id_kind"]=="feature_id" else target["properties"].get(config["target_id_field"]))
        if key in ids:raise ValueError(f"Duplicate target ID: {key}")
        ids.add(key)
        coverage=target["coverage_fraction"];support=target["edge_count"]>0
        full=abs(target["area_m2"]-target["intersection_area_m2"])<=target["area_tolerance_m2"]
        coverage_pass=full if minimum==1 else coverage>=minimum
        actual=observed.get(key)
        estimates={"uniform":target["uniform_estimate"] if support else None,
                   "auxiliary":target["ancillary_estimate"] if support else None}
        model={}
        for variant,estimate in estimates.items():
            present=_number(estimate) and estimate>=0
            if estimate is not None and not present:raise ValueError("Invalid model estimate")
            status=("no_source_support" if not support else "below_coverage" if not coverage_pass else
                    "model_missing" if not present else "numeric_only" if not has_observations else
                    "missing_observation" if actual is None else "eligible")
            model[variant]={"estimate":estimate,"status":status,
                            "signed_error":None,"absolute_error":None,"relative_absolute_error":None}
        pair_status=("no_source_support" if not support else "below_coverage" if not coverage_pass else
                     "model_missing" if any(m["status"]=="model_missing" for m in model.values()) else
                     "numeric_only" if not has_observations else "missing_observation" if actual is None else "scored")
        if pair_status=="scored":
            for variant in VARIANTS:model[variant].update(_error(estimates[variant],actual))
        delta=(estimates["auxiliary"]-estimates["uniform"]) if all(v is not None for v in estimates.values()) else None
        if delta is not None and not math.isfinite(delta):raise ValueError("Non-finite model difference")
        rows.append({"target_key":target["target_key"],"stable_id":key,"geometry":target["geometry"],
                     "coverage_fraction":coverage,"coverage_pass":coverage_pass,"source_supported":support,
                     "observed":actual,"observation_present":key in observed,"status":pair_status,
                     "difference":delta,"models":model})
    unmatched=[{"stable_id":key,"observed":observed[key],"status":"unmatched_observation_id"} for key in sorted(set(observed)-ids)]
    return rows,unmatched

def compare_paired(mode,payload,expected_sha,observation_raw,config):
    observed=_validate_config(config,observation_raw);has_observations=observation_raw is not None
    predicted=_bound_pair(mode,payload,expected_sha)
    metadata=predicted["metadata"];totals=predicted["totals"]
    if config["estimate_unit"]!=metadata["value_unit"]:raise ValueError("Unit differs from the checked allocation")
    rows,unmatched=_pair_rows(predicted["targets"],observed,config,has_observations)
    counts=Counter(r["status"] for r in rows);metrics={};availability={}
    paired_sample=[{"target_key":r["target_key"],"stable_id":r["stable_id"],"observed":r["observed"]} for r in rows if r["status"]=="scored"]
    paired_hash=_sha(paired_sample)
    for variant in VARIANTS:
        projected=[{**r["models"][variant],"status":r["status"]} for r in rows]
        metrics[variant]=_metrics(projected)
        availability[variant]={"estimate_available":sum(r["models"][variant]["estimate"] is not None for r in rows),
            "coverage_eligible":sum(r["models"][variant]["status"] in ("eligible","missing_observation","numeric_only") for r in rows),
            "individually_eligible":sum(r["models"][variant]["status"]=="eligible" for r in rows),
            "paired_scored":counts["scored"],"eligible_but_not_paired":sum(r["models"][variant]["status"]=="eligible" and r["status"]!="scored" for r in rows),
            **{k:sum(r["models"][variant]["status"]==k for r in rows) for k in ("no_source_support","below_coverage","missing_observation","model_missing","numeric_only")}}
        if metrics[variant]["scored"]!=len(paired_sample):raise ValueError("Pair sample invariant failed")
    balance={"source_total":totals["source_total"],"uniform":{"allocated":totals["uniform_allocated"],"residual":totals["uniform_residual"],"conservation_error":totals["uniform_conservation_error"]},
             "auxiliary":{"allocated":totals["ancillary_allocated"],"residual":totals["ancillary_residual"],"conservation_error":totals["ancillary_conservation_error"]},
             "tolerance":totals["tolerance"],"source_area_m2":totals["source_area_m2"],"classified_area_m2":totals["classified_area_m2"],"unclassified_area_m2":totals["unclassified_area_m2"]}
    result={"schema":SCHEMA,"config":config,"allocation_mode":mode,"allocation_sha256":expected_sha,
            "downstream_sha256":predicted["sha256"],"uniform_baseline_sha256":metadata["baseline_sha256"],"auxiliary_comparison_sha256":predicted["sha256"],
            "allocation_payload_canonical_sha256":_sha(payload),"observation_raw_sha256":_hash(observation_raw) if has_observations else None,
            "source_raw_sha256":metadata["source_raw_sha256"],"target_raw_sha256":metadata["target_raw_sha256"],"ancillary_raw_sha256":metadata["ancillary_raw_sha256"],
            "source_canonical_sha256":metadata["source_canonical_sha256"],"target_canonical_sha256":metadata["target_canonical_sha256"],
            "ancillary_canonical_sha256":metadata["ancillary_canonical_sha256"],"area_crs":metadata["area_crs"],"model_configuration":predicted["config"],
            "has_observations":has_observations,"pair_sample_sha256":paired_hash,"pair_sample":paired_sample,
            "balance":balance,"metrics":metrics,"availability":availability,
            "counts":{"targets":len(rows),"observation_rows":len(observed),"matched_id":sum(r["observation_present"] for r in rows),
                      "missing_observation_any":sum(r["observed"] is None for r in rows) if has_observations else None,
                      "unmatched_observation":len(unmatched),**{k:counts[k] for k in ("scored","no_source_support","below_coverage","missing_observation","model_missing","numeric_only")}},
            "rows":rows,"unmatched_observations":unmatched,
            "limitations":["Both models are recomputed by one existing bound auxiliary comparison, on the same source, target, ID, CRS and declared unit.",
                           "Absolute/relative error metrics for both models use exactly the same common eligible observed targets. A model missing estimate excludes that target from both metrics. Zero observations remain in absolute metrics only.",
                           "Without observations there are only numerical differences and model balances; no error or accuracy metric is available.",
                           "Both balances concern the full source and target extent, not only the scored sample; excluded observations do not redistribute mass.",
                           "Auxiliary weights are user-declared model assumptions. Same-source or unknown samples do not demonstrate external generalization. A lower error on this sample does not prove a generally better model."]}
    result["sha256"]=_sha(result)
    return export_pair(result)

def export_pair(result):
    fields=["validation_sha256","target_key","stable_id","status","coverage_fraction","source_supported","observation_present","observed","difference"]
    for variant in VARIANTS:fields += [variant+"_"+k for k in ("status","estimate","signed_error","absolute_error","relative_absolute_error")]
    def flatten(row):
        out={k:row.get(k) for k in fields};out["validation_sha256"]=result["sha256"]
        for variant in VARIANTS:
            for k,v in row.get("models",{}).get(variant,{}).items():out[variant+"_"+k]=v
        return out
    stream=io.StringIO(newline="");writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for row in result["rows"]+result["unmatched_observations"]:
        writer.writerow({k:_csv_safe(v) for k,v in flatten(row).items()})
    geo={"type":"FeatureCollection","features":[{"type":"Feature","id":r["target_key"],"geometry":r["geometry"],"properties":flatten(r)} for r in result["rows"]]}
    return {"result":result,"evidence_json":_json(result),"csv":stream.getvalue(),"geojson":_json(geo)}
