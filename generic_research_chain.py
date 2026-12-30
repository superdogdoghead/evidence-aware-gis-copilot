"""Recompute two compatible controlled runs, then compare on the entire declared lattice.

No new estimator; derive tables in memory for the existing scenario and interval engines.
Only rebind from originals, never accept client-authored estimates as verified parents.
"""
import base64
import csv
import io
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from generic_controlled_grid_benchmark import run_controlled
from generic_grid_cross_scale import _parse
from generic_point_review import _json, _sha
from generic_research_bundle import build_bundle, digest, encode
from generic_scenario_comparison import comparison as compare_scenarios
from generic_interval_diagnostics import comparison as compare_intervals

SCHEMA = "research-workflow-chain/1"
LIMIT = 2000
METHODS = ["Uniform", "Weight A", "Weight B"]
PARENT = {"payload", "expected_sha256"}

def _csv(header, rows):
    f = io.StringIO(newline="")
    writer = csv.writer(f)
    writer.writerow(header)
    writer.writerows(rows)
    return f.getvalue()

def _check(a, b, sensitivity):
    if type(sensitivity) is not bool:
        raise ValueError("Explicit sensitivity-range choice required")
    for item in (a, b):
        if not isinstance(item, dict) or set(item) != PARENT or not isinstance(item["payload"], dict):
            raise ValueError("Two original controlled payloads and expected parent fingerprints required")
        p = item["payload"]
        if set(p) != {"reconciliation", "raster_base64", "raster_config"}:
            raise ValueError("Original controlled run payload required")
        if not isinstance(item["expected_sha256"], str) or len(item["expected_sha256"]) != 64:
            raise ValueError("Expected parent fingerprint required")
    if a["payload"]["reconciliation"] != b["payload"]["reconciliation"]:
        raise ValueError("Different original sources, scope, grid configuration or statistical declarations; begin a new paired comparison")
    if a["expected_sha256"] == b["expected_sha256"]:
        raise ValueError("Choose distinct controlled weight methods; identical parents")
    # Same TIFF with distinct band/weight semantics is permitted, mere metadata rename is not.
    p, q = (item["payload"] for item in (a,b))
    keys = ("band", "weight_mode")
    if p["raster_base64"] == q["raster_base64"] and all(p["raster_config"].get(k) == q["raster_config"].get(k) for k in keys):
        raise ValueError("Distinct weight data or band/weight semantics required")

def _recompute(item):
    result = run_controlled(**item["payload"])
    if result["result"]["sha256"] != item["expected_sha256"]:
        raise ValueError("Current recomputation differs from expected parent fingerprint; source or settings changed")
    return result

def _package(chain, blobs):
    blobs = {**blobs, "chain.json": encode(chain)}
    manifest = {"schema": "research-chain-archive/1", "chain_sha256": chain["sha256"],
                "raw_inputs_included": False, "parent_hashes": [p["sha256"] for p in chain["parents"]],
                "artifacts": {k: {"sha256": digest(v), "bytes": len(v)} for k,v in blobs.items()}}
    blobs["manifest.json"] = encode(manifest)
    if sum(map(len, blobs.values())) > 64*1024*1024:
        raise ValueError("Combined research archive exceeds 64 MiB; reduce scope")
    stream = io.BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        for name,value in sorted(blobs.items()):
            info = ZipInfo(name, (1980,1,1,0,0,0));info.compress_type = ZIP_DEFLATED
            z.writestr(info, value)
    return stream.getvalue()

def compare(a, b, sensitivity, evidence=None):
    if evidence is not None:
        old = _parse(evidence, "Saved research chain")
        if old.get("schema") != SCHEMA or old.get("sha256") != _sha({k:v for k,v in old.items() if k != "sha256"}):
            raise ValueError("Saved research chain seal mismatch")
    _check(a,b,sensitivity)
    aa,bb = _recompute(a),_recompute(b)
    ar,br = aa["result"],bb["result"]
    support_keys = ("fine_binding","fine_csv_bytes_sha256","fine_config","fine_mapping","coarse_config","coarse_binding",
                    "agreement","native_crs","native_scope_bounds","totals")
    if any(ar[k]!=br[k] for k in support_keys) or ar.get("fine_preclip")!=br.get("fine_preclip"):
        raise ValueError("Parent spatial or statistical support differs")
    controls = [r["controlled_benchmark"] for r in (ar,br)]
    for k in ("derived_source_sha256","derived_target_sha256","derived_observation_sha256","pair_sample_sha256"):
        if controls[0][k] != controls[1][k]:
            raise ValueError("Parent source, target or scored sample differs")
    def slots(r):
        return [{k:c[k] for k in ("grid_column","grid_row","native_bounds_xy","coarse_key","stable_id","publication_state","published_value")} for c in r["cells"]]
    cells = slots(ar)
    if cells != slots(br) or len(cells) != ar["totals"]["expected"]:
        raise ValueError("Complete grid publication mask differs")
    if len(cells)>LIMIT:
        raise ValueError("Linked comparison supports at most 2,000 declared grid slots; subset explicitly")
    pairs = [json.loads(o["paired_json"]) for o in (aa,bb)]
    if any(p["config"]["relationship"] != "same_source" for p in pairs):
        raise ValueError("Only same-source controlled parents are allowed")
    records = [{r["stable_id"]:r for r in p["rows"]} for p in pairs]
    published_ids = {c["stable_id"] for c in cells if c["published_value"] is not None}
    if set(records[0]) != published_ids or set(records[1]) != published_ids:
        raise ValueError("Parent published target IDs differ")
    tab=[]; refs=[]; ranges=[]
    for c in cells:
        # Lattice ID works even for unpublished cells with no source stable ID.
        ident=f"cell:{c['grid_column']}/{c['grid_row']}"
        c["slot_id"]=ident
        if c["published_value"] is None:
            vals=[None]*3
        else:
            p,q=(m[c["stable_id"]] for m in records)
            if p["observed"]!=c["published_value"] or q["observed"]!=c["published_value"] or p["status"]!=q["status"] or p["models"]["uniform"]["estimate"]!=q["models"]["uniform"]["estimate"]:
                raise ValueError("Parent reference, eligibility or uniform baseline differs")
            vals=[p["models"]["uniform"]["estimate"],p["models"]["auxiliary"]["estimate"],q["models"]["auxiliary"]["estimate"]] if p["status"] == "scored" else [None]*3
        tab.append([ident,*vals]);refs.append([ident,c["published_value"]])
        ranges.append([ident,*( [min(vals[0],vals[1]),max(vals[0],vals[1]),min(vals[0],vals[2]),max(vals[0],vals[2])] if all(v is not None for v in vals) else [None]*4 )])
    source=ar["agreement"]
    common={"quantity":source["indicator"],"unit":source["unit"],"period":source["date"],
        "support":f"Verified {ar['native_crs']} lattice slots; {len(cells)} expected, {ar['totals']['published']} published; missing slots kept as null."}
    base="Exact recomputed same-source controlled parents: "+ar["sha256"]+" / "+br["sha256"]
    raw=_csv(["slot_id",*METHODS],tab);reference=_csv(["slot_id","observed"],refs)
    config={"id_column":"slot_id","columns":METHODS,"baseline":METHODS[0],**common,"semantics":"additive_total","source":base,"confirmed":True,
            "reference":{"id_column":"slot_id","value_column":"observed",**common,"semantics":"additive_total","source":source["reference"],"relationship":"same_source","confirmed":True}}
    scenario=compare_scenarios(raw,config,reference)
    if scenario["result"]["sample"]["common_n"]!=pairs[0]["metrics"]["uniform"]["scored"]:
        raise ValueError("Linked common sample differs from original controlled scored sample")
    # Exact same public support, same methods; compare uses a different, full-lattice roster.
    for model,(pair,key) in zip(scenario["result"]["models"],[(pairs[0],"uniform"),(pairs[0],"auxiliary"),(pairs[1],"auxiliary")]):
        import math
        for metric in ("mae","rmse","bias","mean_absolute_relative_error"):
            x,y=model["reference_metrics"][metric],pair["metrics"][key][metric]
            if (x is None)!=(y is None) or x is not None and not math.isclose(x,y,abs_tol=1e-10,rel_tol=1e-10):
                raise ValueError("Linked comparison metrics differ from original parent metrics")
    interval=None
    blobs={"parents/A.zip":build_bundle(aa),"parents/B.zip":build_bundle(bb),
           "scenario/evidence.json":scenario["evidence_json"].encode(),"scenario/comparison.csv":scenario["csv"].encode(),
           "derived/scenarios.csv":raw.encode(),"derived/reference.csv":reference.encode()}
    if sensitivity:
        iraw=_csv(["slot_id","a_lower","a_upper","b_lower","b_upper"],ranges)
        ic={"id_column":"slot_id","methods":[{"label":"Uniform vs Weight A","lower":"a_lower","upper":"a_upper","point":None},{"label":"Uniform vs Weight B","lower":"b_lower","upper":"b_upper","point":None}],
            "kind":"sensitivity_range","nominal":None,"quantiles":None,**common,"point_statistic":None,
            "source":"Deterministic min/max of Uniform vs each weight; not probabilistic. "+base,"confirmed":True,"reference":None}
        interval=compare_intervals(iraw,ic)
        blobs.update({"interval/evidence.json":interval["evidence_json"].encode(),"interval/diagnostics.csv":interval["csv"].encode(),"derived/ranges.csv":iraw.encode()})
    chain={"schema":SCHEMA,"parents":[{"label":label,"sha256":r["sha256"],"evidence_bytes_sha256":digest(o["evidence_json"].encode()),
            "weight_sha256":c["raster_raw_sha256"],"weight_config":c["raster_config"],"derived_target_sha256":c["derived_target_sha256"],
            "paired_validation_sha256":c["paired_validation_sha256"]} for label,r,o,c in zip(("A","B"),(ar,br),(aa,bb),controls)],
           "support":{**{k:ar[k] for k in support_keys},"fine_preclip":ar.get("fine_preclip"),"slots":cells},
           "scenario":scenario["result"],"interval":interval["result"] if interval else None,
           "limitations":["Both original controlled experiments recomputed from bound inputs. Hashes do not authenticate source or declarations.",
             "Same-source comparison; no independent truth or prediction of unreported cells. All 100% of declared slots retained, missing never zero.",
             "Official coarse publication values used only for reconciliation, not as model input.",
             "Optional deterministic sensitivity ranges are explicitly selected, not probability intervals; no score or coverage."]}
    chain["sha256"]=_sha(chain)
    if evidence is not None and old["sha256"] != chain["sha256"]:
        raise ValueError("Saved research chain differs from recomputed current original inputs or sensitivity choice")
    blobs["README.txt"]=("GIS Copilot | Linked controlled research chain\n"
      "Preserve original fine/coarse CSV or ZIP and both TIFFs separately. No raw originals bundled.\n"
      "Reopen: rebuild same original fine/coarse input and settings, run weight A, retain it, run weight B. Select extracted chain.json and same sensitivity choice; verify chain. Parent ZIPs retain original P0 project restore.\n"
      "All hashes are integrity, not authentication. Derived geometry/values may be sensitive; review before sharing. Same-source, no independent validation or unpublished-cell prediction.\n").encode()
    return {"result":chain,"evidence_json":_json(chain),"bundle_base64":base64.b64encode(_package(chain,blobs)).decode("ascii")}
