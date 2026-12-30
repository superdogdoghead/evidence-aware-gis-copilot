"""Compare already-computed nonnegative quantities on a common stable-ID roster.

Reuse the observation parser, metrics and evidence sealing. No model is fitted.
"""
import csv
import io
import math
from collections import Counter
from generic_observation_validation import _observations, _label, _metrics, _hash
from generic_point_review import _json, _sha, _csv_safe
from generic_grid_cross_scale import _parse

SCHEMA = "research-scenario-comparison/1"
LIMIT = 2000
CONFIG = {"id_column","columns","baseline","quantity","unit","period","support","semantics","source","confirmed","reference"}
REF = {"id_column","value_column","quantity","unit","period","support","semantics","source","relationship","confirmed"}
def checked_config(config, reference_raw):
    if not isinstance(config,dict) or set(config)!=CONFIG or config["confirmed"] is not True:
        raise ValueError("Confirm scenario quantity, unit, period, support, semantics and source")
    for key in ("id_column","baseline","quantity","unit","period","support","source"):
        _label(config[key],key,500 if key in ("support","source") else 120)
    cols=config["columns"]
    if not isinstance(cols,list) or not 3<=len(cols)<=6:
        raise ValueError("Choose 3 to 6 distinct scenario columns")
    for c in cols: _label(c,"scenario column",120)
    if len(set(cols))!=len(cols) or config["id_column"] in cols or config["baseline"] not in cols:
        raise ValueError("Scenario columns, stable ID and baseline must be distinct and valid")
    if config["semantics"] not in ("additive_total","intensive"):
        raise ValueError("Declare additive total or intensive quantity")
    ref=config["reference"]
    if (ref is None)!=(reference_raw is None):
        raise ValueError("Reference CSV and explicit declaration must be supplied together")
    if ref is not None:
        if not isinstance(ref,dict) or set(ref)!=REF or ref["confirmed"] is not True:
            raise ValueError("Confirm reference mapping, comparability and relationship")
        for key in ("id_column","value_column","quantity","unit","period","support","source"):
            _label(ref[key],"reference "+key,500 if key in ("support","source") else 120)
        if any(ref[k]!=config[k] for k in ("quantity","unit","period","support","semantics")):
            raise ValueError("Reference quantity, unit, period, support and semantics must exactly match scenarios; harmonize explicitly outside this tool")
        if ref["relationship"] not in ("independent","same_source","unknown"):
            raise ValueError("Declare reference relationship")
    return cols,ref

def metric_row(estimate, observed):
    signed=estimate-observed
    absolute=abs(signed)
    return {"status":"scored","signed_error":signed,"absolute_error":absolute,
            "relative_absolute_error":absolute/observed if observed>0 else None}

def comparison(raw,config,reference_raw=None):
    cols,ref=checked_config(config,reference_raw)
    # All columns are parsed by the existing bounded UTF-8 stable-ID reader.
    values={column:_observations(raw,config["id_column"],column) for column in cols}
    roster=sorted(values[cols[0]])
    if len(roster)>LIMIT:
        raise ValueError("Scenario comparison supports at most 2,000 roster IDs; subset explicitly")
    obs=_observations(reference_raw,ref["id_column"],ref["value_column"]) if ref else {}
    if len(obs)>LIMIT: raise ValueError("Reference supports at most 2,000 IDs")
    common=[i for i in roster if all(values[c][i] is not None for c in cols)]
    common_set=set(common)
    scored=[i for i in common if obs.get(i) is not None] if ref else []
    scored_set=set(scored)
    base=config["baseline"]
    model_summary=[]
    for c in cols:
        deltas=[values[c][i]-values[base][i] for i in common]
        refrows=[metric_row(values[c][i],obs[i]) for i in scored]
        model_summary.append({
            "column":c,"available_n":sum(v is not None for v in values[c].values()),
            "missing_n":sum(v is None for v in values[c].values()),
            "common_n":len(common),
            "mean":math.fsum(values[c][i]/len(common) for i in common) if common else None,
            "common_total":math.fsum(values[c][i] for i in common) if common and config["semantics"]=="additive_total" else None,
            "mean_delta":math.fsum(v/len(deltas) for v in deltas) if deltas else None,
            "mean_absolute_delta":math.fsum(abs(v)/len(deltas) for v in deltas) if deltas else None,
            "reference_metrics":_metrics(refrows) if ref else None,
        })
    rows=[]
    for i in roster:
        complete=i in common_set
        observed=obs.get(i)
        m=[values[c][i] for c in cols]
        delta=[v-values[base][i] for v in m] if complete else [None]*len(cols)
        errs=[metric_row(v,observed) for v in m] if i in scored_set else [None]*len(cols)
        if not complete: state="incomplete_scenarios"
        elif not ref: state="scenario_only"
        elif i not in obs: state="reference_id_absent"
        elif observed is None: state="reference_value_missing"
        else: state="scored"
        rows.append({"stable_id":i,"status":state,"values":m,"observation":observed,
                     "baseline_deltas":delta,"spread":max(m)-min(m) if complete else None,"errors":errs})
    states=dict(Counter(r["status"] for r in rows))
    result={"schema":SCHEMA,"config":config,
            "inputs":{"scenario_csv_sha256":_hash(raw),"reference_csv_sha256":_hash(reference_raw) if ref else None},
            "sample":{"roster_n":len(roster),"common_n":len(common),"common_ids_sha256":_sha(common),
                      "reference_scored_n":len(scored) if ref else None,
                      "reference_scored_ids_sha256":_sha(scored) if ref else None,
                      "reference_outside_roster_ids":sorted(set(obs)-set(roster)),
                      "reference_rows":len(obs) if ref else None,"status_counts":states},
            "models":model_summary,"rows":rows,
            "limitations":[
                "Precomputed scenario estimates only. No estimator is fitted or reproduced.",
                "All scenario means, totals and baseline contrasts use the intersection of complete IDs; reference metrics use one further common numeric reference subset.",
                "A stable-ID match does not authenticate geometry, spatial support, provenance, sample representativeness or independence. All semantics and comparability (including the statistic being compared) are declarations.",
                "Reference errors are calculated only for the common numeric subset. Relative errors exclude zero observations; missing values are not zero.",
                "Totals are provided only for declared additive quantities on the common roster. Intensive quantities are not summed; means are equally weighted IDs.",
                "Scenario spread or difference is not a confidence interval; no scenario is automatically most correct."
            ]}
    if not ref: result["limitations"].append("No external reference supplied; model differences are not accuracy.")
    elif ref["relationship"]!="independent": result["limitations"].append("Reference is same-source or independence unknown; metrics do not establish independent validation.")
    else: result["limitations"].append("Independence is user-declared, not independently established by this application.")
    result["sha256"]=_sha(result)
    return deliver(result)

def deliver(result):
    cols=result["config"]["columns"]; output=io.StringIO(newline="")
    writer=csv.writer(output)
    headers=["stable_id","status","observation","spread"]+[f"scenario_{n}_{metric}" for n in range(1,len(cols)+1) for metric in ("value","baseline_delta","signed_error")]
    writer.writerow(headers+["evidence_sha256"])
    for r in result["rows"]:
        row=[_csv_safe(r["stable_id"]),r["status"],r["observation"],r["spread"]]
        for v,d,e in zip(r["values"],r["baseline_deltas"],r["errors"]):
            row.extend((v,d,e["signed_error"] if e else None))
        writer.writerow(row+[result["sha256"]])
    return {"result":result,"evidence_json":_json(result),"csv":output.getvalue()}

def reopen(raw,config,reference_raw,evidence):
    old=_parse(evidence,"Saved scenario comparison")
    if old.get("schema")!=SCHEMA or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):
        raise ValueError("Saved scenario evidence schema or seal mismatch")
    new=comparison(raw,config,reference_raw)
    if old["sha256"]!=new["result"]["sha256"]:
        raise ValueError("Saved scenario comparison differs from current source bytes or declarations")
    return new
