"""Cross-scale publication reconciliation and imported paired error strata.

Reconstruct original inputs; never impute unpublished fine cells. Imported paired
evidence is integrity-checked and geometrically rebound, not re-executed.
"""
import csv, io, json, math
from collections import Counter
from decimal import Decimal
from shapely.geometry import shape, box
from pyproj import CRS
from generic_grid_support import reconstruct_grid,_setting_decimal,_unique_pairs
from generic_grid_allocation_workflow import grid_binding
from generic_observation_validation import _metrics,_hash,_label,_stable_id
from generic_paired_method_validation import _error,VARIANTS
from generic_point_review import _json,_sha,_number,_csv_safe,_crs

SCHEMA="grid-cross-scale-reconciliation/1"
LIMIT=10000

def _parse(raw,label,limit=20*1024*1024):
    if not isinstance(raw,str) or not 0<len(raw.encode("utf8"))<=limit:
        raise ValueError(f"{label}: bounded UTF-8 data required")
    try:
        d=json.loads(raw,object_pairs_hook=_unique_pairs)
    except (ValueError,RecursionError) as e:
        raise ValueError(f"{label}: invalid JSON") from e
    if not isinstance(d,dict):raise ValueError(f"{label}: object required")
    return d

def _csv_info(g,label):
    ev=g["evidence"];cv=ev.get("csv_conversion")
    if not cv:raise ValueError(f"{label}: checked documented CSV grid required")
    doc=json.loads(g["support_json"]);key=cv["mapping"]["value_field"]
    vals={f["id"]:f["properties"][key] for f in doc["features"]}
    if any(not _number(v) or v<0 for v in vals.values()):
        raise ValueError(f"{label}: nonnegative additive published counts required")
    return ev,cv,vals,doc

def _metric_rows(rows):
    return {k:_metrics([{**r["models"][k],"status":r["status"]} for r in rows]) for k in VARIANTS}

def _import_pair(raw,target_raw,fine_doc,values,crs,agreement):
    if (raw is None)!=(target_raw is None):raise ValueError("Both original target GeoJSON and saved paired validation are required")
    if raw is None:return None,{}
    pair=_parse(raw,"Paired validation")
    if pair.get("schema")!="paired-allocation-observation-validation/1" or pair.get("sha256")!=_sha({k:v for k,v in pair.items() if k!="sha256"}) or pair.get("has_observations") is not True:
        raise ValueError("Saved paired observation evidence seal or schema mismatch")
    conf=pair["config"]
    if conf.get("variant")!="both" or conf.get("id_kind")!="feature_id" or conf.get("confirmed") is not True:
        raise ValueError("Paired evidence must use original target feature IDs")
    if any(conf.get(k)!=agreement["unit"] for k in ("estimate_unit","observation_unit")) or any(conf.get(k)!=agreement["date"] for k in ("estimate_date","observation_date")):
        raise ValueError("Paired evidence unit or date differs from confirmed cross-scale definition")
    target=_parse(target_raw,"Original target",8*1024*1024)
    if pair.get("target_raw_sha256")!=_hash(target_raw) or pair.get("target_canonical_sha256")!=_sha(target):
        raise ValueError("Original target bytes do not match paired evidence")
    tcrs,_=_crs(target,pair["model_configuration"]["target_crs"])
    if not tcrs.equals(crs,ignore_axis_order=True):
        raise ValueError("Cross-scale imported target must use the same verified native metre CRS")
    ff={_stable_id(f["id"]):shape(f["geometry"]) for f in fine_doc["features"]}
    tkeys=set()
    for f in target.get("features",[]):
        ident=_stable_id(f.get("id"))
        if ident in tkeys or ident not in ff or not shape(f["geometry"]).equals(ff[ident]):
            raise ValueError("Target ID/geometry is not a unique published fine grid support")
        tkeys.add(ident)
    rows=pair.get("rows")
    if not isinstance(rows,list) or not 0<len(rows)<=LIMIT:raise ValueError("Invalid paired target rows")
    byid={};sample=[]
    for r in rows:
        ident=_stable_id(r.get("stable_id"))
        if ident in byid or ident not in tkeys:raise ValueError("Duplicate or unknown paired target ID")
        byid[ident]=r
        if r.get("status") not in ("scored","no_source_support","below_coverage","model_missing","missing_observation"):
            raise ValueError("Invalid paired row status")
        actual=r.get("observed")
        if actual is not None and (not _number(actual) or actual!=values[ident]):
            raise ValueError("Paired observation value differs from published fine CSV")
        if r.get("status")=="scored":
            if actual is None or r.get("coverage_pass") is not True or r.get("source_supported") is not True:
                raise ValueError("Scored row lacks eligible observed support")
            sample.append({"target_key":r["target_key"],"stable_id":ident,"observed":actual})
        for k in VARIANTS:
            m=r["models"][k];est=m.get("estimate")
            if est is not None and (not _number(est) or est<0):raise ValueError("Invalid paired estimate")
            if r["status"]=="scored":
                if est is None or any(m.get(a)!=v for a,v in _error(est,actual).items()):raise ValueError("Paired error row inconsistent")
            elif any(m.get(a) is not None for a in ("signed_error","absolute_error","relative_absolute_error")):
                raise ValueError("Unscored row has a numerical error")
    if set(byid)!=tkeys or pair.get("pair_sample")!=sample or pair.get("pair_sample_sha256")!=_sha(sample):
        raise ValueError("Paired target or common scored sample mismatch")
    if pair.get("metrics")!=_metric_rows(rows):raise ValueError("Paired global metrics mismatch")
    return {"evidence_sha256":pair["sha256"],"evidence_raw_sha256":_hash(raw),"target_raw_sha256":_hash(target_raw),
            "pair_sample_sha256":pair["pair_sample_sha256"],"relationship":conf["relationship"],
            "unmatched_observation_count":len(pair.get("unmatched_observations",[])),
            "full_metrics":pair["metrics"],"target_count":len(rows)},byid

def reconcile(fine_raw,fine_config,fine_binding,coarse_raw,coarse_config,agreement,paired_evidence=None,target_raw=None):
    if not isinstance(agreement,dict) or set(agreement)!={"indicator","unit","date","reference","confirmed"} or agreement["confirmed"] is not True:
        raise ValueError("Confirm identical published indicator, unit, date and source definition")
    for k in ("indicator","unit","date","reference"):_label(agreement[k],k,500)
    fine=reconstruct_grid(fine_raw,fine_config)
    if grid_binding(fine)!=fine_binding:raise ValueError("Checked fine grid binding mismatch")
    ev,cv,values,doc=_csv_info(fine,"Fine grid")
    scope=cv["mapping"]["scope"]
    if scope is None:raise ValueError("Explicit complete fine-grid rectangle required")
    if not isinstance(coarse_config,dict) or set(coarse_config)!=set(fine_config) or coarse_config.get("confirmed") is not True:
        raise ValueError("Confirm coarse grid metadata")
    _label(coarse_config["metadata_reference"],"coarse grid reference",500)
    if coarse_config["position"] not in ("center","lower_left"):raise ValueError("Coarse point convention required")
    crs=CRS.from_user_input(ev["native_crs"]);cc=CRS.from_user_input(coarse_config["crs"])
    if not cc.equals(crs,ignore_axis_order=True):raise ValueError("Fine and coarse grid CRS must match")
    sx,sy,fs=(_setting_decimal(fine_config[k],k) for k in ("origin_x","origin_y","size_m"))
    cx,cy,cs=(_setting_decimal(coarse_config[k],k) for k in ("origin_x","origin_y","size_m"))
    if not fs<cs<=100000 or cs%fs or (sx-cx)%fs or (sy-cy)%fs:
        raise ValueError("Coarse side must be a larger integral multiple of fine side, with aligned origins")
    c0,r0,c1,r1=scope
    bounds=[sx+c0*fs,sy+r0*fs,sx+c1*fs,sy+r1*fs]
    if any((v-o)%cs for v,o in zip(bounds,[cx,cy,cx,cy])):
        raise ValueError("Declared fine scope must contain only complete coarse cells")
    lc,lr,uc,ur=[int((v-o)/cs) for v,o in zip(bounds,[cx,cy,cx,cy])]
    groups={}
    for rr in range(lr,ur):
        for col in range(lc,uc):
            x,y=cx+col*cs,cy+rr*cs
            groups[(col,rr)]={"coarse_key":f"{col}/{rr}","column":col,"row":rr,"native_bounds_xy":list(map(float,[x,y,x+cs,y+cs])),
                "expected":int(cs/fs)**2,"published":0,"reported_missing":0,"unpublished":0,"zero":0,"positive":0,
                "fine_published_total":None,"official_coarse_value":None,"coarse_publication_state":"not_provided" if coarse_raw is None else "not_in_uploaded_coarse_csv",
                "official_coarse_id":None,"pair_status_counts":{},"paired_metrics":None}
    keyed_values={k:[] for k in groups};pairgroup={k:[] for k in groups}
    def group_for(cell):
        x,y=sx+cell["grid_column"]*fs,sy+cell["grid_row"]*fs
        # Decimal // truncates toward zero; floor explicitly for grids west/south of origin.
        c=int(((x-cx)/cs).to_integral_value(rounding="ROUND_FLOOR"));r=int(((y-cy)/cs).to_integral_value(rounding="ROUND_FLOOR"))
        if (c,r) not in groups:raise ValueError("Cell outside full coarse scope")
        return (c,r)
    binding,pairs=_import_pair(paired_evidence,target_raw,doc,values,crs,agreement)
    cells=[]
    for rec in cv["records"]+cv["unpublished"]:
        key=group_for(rec);group=groups[key];state=rec["state"];ident=rec.get("source_id")
        cell={"grid_column":rec["grid_column"],"grid_row":rec["grid_row"],"native_bounds_xy":rec["native_bounds_xy"],"coarse_key":group["coarse_key"],"stable_id":ident,"publication_state":state,"published_value":None,"pair_status":None,"model_errors":None}
        if state=="unpublished":group["unpublished"]+=1
        elif state=="reported_missing":group["reported_missing"]+=1
        else:
            v=values[ident];group["published"]+=1;group["zero" if v==0 else "positive"]+=1
            keyed_values[key].append(v);cell["published_value"]=v
            if binding:
                row=pairs.get(ident)
                cell["pair_status"]=row["status"] if row else "no_pair_target"
                counts=group["pair_status_counts"];counts[cell["pair_status"]]=counts.get(cell["pair_status"],0)+1
                if row:
                    pairgroup[key].append(row)
                    if row["status"]=="scored":cell["model_errors"]={k:row["models"][k]["signed_error"] for k in VARIANTS}
        cells.append(cell)
    coarse_binding=None
    if coarse_raw is not None:
        coarse=reconstruct_grid(coarse_raw,coarse_config);ce,ccv,cvals,_=_csv_info(coarse,"Coarse grid");coarse_binding={"binding":grid_binding(coarse),"csv_bytes_sha256":ccv["csv_bytes_sha256"],"mapping":ccv["mapping"]}
        if "preclip" in ccv:
            if ccv["preclip"]["config"]["bounds"]!=list(map(float,bounds)):raise ValueError("Coarse clipping extent differs from declared full fine scope")
            coarse_binding["preclip"]=ccv["preclip"]
        for rec in ccv["records"]:
            key=(rec["grid_column"],rec["grid_row"])
            if key not in groups:raise ValueError("Coarse CSV row outside declared complete support")
            g=groups[key];g["coarse_publication_state"]=rec["state"];g["official_coarse_id"]=rec["source_id"]
            if rec["state"]!="reported_missing":g["official_coarse_value"]=cvals[rec["source_id"]]
    for key,g in groups.items():
        if g["published"]+g["reported_missing"]+g["unpublished"]!=g["expected"]:raise ValueError("Fine scope count mismatch")
        if keyed_values[key]:g["fine_published_total"]=math.fsum(keyed_values[key])
        a,b=g["fine_published_total"],g["official_coarse_value"]
        g["published_difference"]=a-b if a is not None and b is not None else None
        if binding:g["paired_metrics"]=_metric_rows(pairgroup[key])
    rows=list(groups.values())
    if binding:
        if sum(g["paired_metrics"]["uniform"]["scored"] for g in rows)!=binding["full_metrics"]["uniform"]["scored"]:raise ValueError("Coarse scored groups do not reconcile to full paired sample")
    comparable=[g for g in rows if g["published_difference"] is not None]
    totals={"expected":sum(g["expected"] for g in rows),**{k:sum(g[k] for g in rows) for k in ("published","reported_missing","unpublished","zero","positive")},
            "fine_published_total":math.fsum(g["fine_published_total"] for g in rows if g["fine_published_total"] is not None),
            "official_coarse_total":math.fsum(g["official_coarse_value"] for g in rows) if all(g["official_coarse_value"] is not None for g in rows) else None,
            "comparable_coarse_cells":len(comparable),
            "comparable_fine_total":math.fsum(g["fine_published_total"] for g in comparable) if comparable else None,
            "comparable_coarse_total":math.fsum(g["official_coarse_value"] for g in comparable) if comparable else None,
            "comparable_difference":math.fsum(g["published_difference"] for g in comparable) if comparable else None}
    result={"schema":SCHEMA,"fine_binding":fine_binding,"fine_csv_bytes_sha256":cv["csv_bytes_sha256"],"fine_config":fine_config,
      "fine_mapping":cv["mapping"],"coarse_config":coarse_config,"coarse_binding":coarse_binding,"agreement":agreement,"native_crs":ev["native_crs"],
      "native_scope_bounds":list(map(float,bounds)),"paired_import":binding,"totals":totals,"groups":rows,"cells":cells,
      "limitations":["Published fine sums versus published coarse values: discrepancy is not a model error or independent truth, nor evidence of any particular confidentiality mechanism.",
        "Unpublished and reported-missing cells have no value; no imputation. Complete aligned geometric support is not complete published coverage.",
        "Pair evidence is an imported, integrity-checked result bound to exact target bytes/geometry and published values; this tool does not recompute its allocation or authenticate its source.",
        "Coarse-error strata use only original shared scored target rows; zero observations excluded from relative metrics."] }
    if "preclip" in cv:result["fine_preclip"]=cv["preclip"]
    result["sha256"]=_sha(result)
    return export(result)

def export(result):
    fields=["coarse_key","column","row","expected","published","reported_missing","unpublished","zero","positive","fine_published_total","official_coarse_id","official_coarse_value","coarse_publication_state","published_difference","paired_status_counts"]
    metrics=["scored","mae","rmse","bias","mean_absolute_relative_error","relative_count","zero_observation_count"]
    fields+= [k+"_"+m for k in VARIANTS for m in metrics]+["evidence_sha256"]
    out=io.StringIO(newline="");w=csv.DictWriter(out,fieldnames=fields);w.writeheader()
    for g in result["groups"]:
        record={k:g.get(k) for k in fields};record["paired_status_counts"]=_json(g["pair_status_counts"]);record["evidence_sha256"]=result["sha256"]
        if g["paired_metrics"]:
            for k in VARIANTS:
                for m in metrics:record[k+"_"+m]=g["paired_metrics"][k][m]
        w.writerow({k:_csv_safe(v) for k,v in record.items()})
    return {"result":result,"evidence_json":_json(result),"csv":out.getvalue()}

def reopen(payload,evidence):
    old=_parse(evidence,"Saved reconciliation")
    if old.get("schema")!=SCHEMA or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):raise ValueError("Saved reconciliation evidence seal mismatch")
    new=reconcile(**payload)
    if new["result"]["sha256"]!=old["sha256"]:raise ValueError("Saved reconciliation differs from current original sources/settings")
    return new
