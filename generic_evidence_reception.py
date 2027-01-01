"""Read-only recipient checks for the project's own bounded export formats.

No archive extraction, source recomputation, SQLite/QGIS/script execution,
network access or claim of scientific truth. Reuse existing seals/validators.
"""
from collections import Counter
import csv
import hashlib
import json
import zlib
from io import BytesIO, StringIO
import re
import stat
import struct
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED

from transport import decode
from generic_foundation import digest
from generic_point_review import _sha
from generic_snapshot import reopen, markdown
from generic_research_bundle import ARTIFACTS, source_record
from generic_export import REVIEW_COLUMNS, PAIR_COLUMNS, sanitize_csv_cell

MAX_UPLOAD = 64*1024*1024
MAX_JSON = 32*1024*1024
MAX_ARCHIVE = 128*1024*1024
MAX_EXPANDED = 192*1024*1024
MAX_MEMBERS = 32
SHA = re.compile(r"[0-9a-f]{64}\Z")
POLYGON = {"project.json","evidence.json","report.md","gis/review-layers.gpkg","gis/review-features.csv","gis/candidate-pairs.csv","README.txt"}
CONTROL = set(ARTIFACTS.values())|{"project.json","README.txt"}
CHAIN = {"parents/A.zip","parents/B.zip","scenario/evidence.json","scenario/comparison.csv","derived/scenarios.csv","derived/reference.csv","chain.json","README.txt"}
INTERVAL = {"interval/evidence.json","interval/diagnostics.csv","derived/ranges.csv"}
ZIP_SCHEMAS = {"polygon-review-bundle/1","research-workflow-bundle/1","research-chain-archive/1"}

def require(ok, message="Inconsistent or unsupported evidence"):
    if not ok: raise ValueError(message)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def fingerprint(value):
    require(isinstance(value,str) and SHA.fullmatch(value),"Invalid SHA-256 reference")
    return value

def doc(raw):
    require(len(raw)<=MAX_JSON,"JSON evidence exceeds 32 MiB")
    value=decode(raw)
    require(type(value) is dict,"Expected a JSON object")
    return value

def sealed(value,schema,key="schema",hash_fn=_sha):
    require(type(value) is dict and value.get(key)==schema,"Unsupported evidence schema/version")
    h=fingerprint(value.get("sha256"))
    require(h==hash_fn({k:v for k,v in value.items() if k!="sha256"}),"Evidence seal mismatch")
    return h

def raw_sources(entries):
    return [{"label":label,"sha256":fingerprint(h),"kind":kind} for label,h,kind in entries if h is not None]

def archive(raw,budget):
    """Bound ZIP central directory before parsing ZipInfo. Never extract files."""
    require(len(raw)<=MAX_UPLOAD and len(raw)>=22,"Archive exceeds compressed limit or is truncated")
    # These exporters produce ordinary single-disk ZIPs without a comment.
    try:
        signature,disk,central_disk,n_disk,n_total,central_size,central_offset,comment=struct.unpack("<4s4H2LH",raw[-22:])
        require(signature==b"PK\x05\x06" and disk==central_disk==0 and comment==0
                and 0<n_disk==n_total<=MAX_MEMBERS and central_size<=128*1024
                and central_offset+central_size==len(raw)-22,"Unsupported ZIP directory, member count, or trailing content")
        with ZipFile(BytesIO(raw)) as z:
            infos=z.infolist();require(len(infos)==n_total,"ZIP member count mismatch")
            seen=set();total=0
            for i in infos:
                name=i.filename
                require(name==i.orig_filename and len(name)<=100 and re.fullmatch(r"[A-Za-z0-9_.\-/]+",name)
                        and all(p not in ("",".","..") for p in name.split("/")) and name not in seen,
                        "Unsafe or duplicate ZIP path")
                require(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG)
                        and not i.flag_bits&1 and i.compress_type in (ZIP_STORED,ZIP_DEFLATED),
                        "Unsupported ZIP member type or encryption")
                seen.add(name);total+=i.file_size
                require(i.file_size<=MAX_ARCHIVE and total<=MAX_ARCHIVE and total<=budget[0],
                        "Uncompressed evidence exceeds local size limit")
            require("manifest.json" in seen,"ZIP manifest missing")
            budget[0]-=total
            blobs={}
            for i in infos:
                with z.open(i) as f:
                    payload=f.read(i.file_size+1)
                require(len(payload)==i.file_size,"ZIP member size mismatch")
                blobs[i.filename]=payload
    except (BadZipFile,RuntimeError,NotImplementedError,struct.error,EOFError,zlib.error) as exc:
        raise ValueError("Invalid or corrupt ZIP archive") from exc
    m=doc(blobs["manifest.json"]);schema=m.get("schema")
    require(schema in ZIP_SCHEMAS,"Unsupported ZIP evidence schema/version")
    expected=POLYGON|({"review.qgs"} if "qgis_project" in m else set()) if schema=="polygon-review-bundle/1" else (
        CONTROL if schema=="research-workflow-bundle/1" else CHAIN|(INTERVAL if "interval/evidence.json" in blobs else set()))
    require(set(blobs)==expected|{"manifest.json"},"Missing or unexpected archive members")
    key="files" if schema=="polygon-review-bundle/1" else "artifacts"
    declared=m.get(key)
    require(type(declared) is dict and set(declared)==expected,"Manifest membership mismatch")
    for name in sorted(expected):
        item=declared[name]
        require(type(item) is dict and set(item)=={"bytes","sha256"} and type(item["bytes"]) is int
                and item["bytes"]==len(blobs[name]) and fingerprint(item["sha256"])==sha(blobs[name]),
                "Manifest bytes/hash mismatch: "+name)
    return schema,blobs,m,len(expected)

def rows(raw,columns):
    reader=csv.reader(StringIO(raw.decode("utf8"),newline=""))
    require(next(reader,None)==list(columns),"Unexpected review CSV columns")
    for row in reader:
        require(len(row)==len(columns),"Malformed review CSV row")
        yield dict(zip(columns,row))

def polygon(blobs,m,n):
    p,status=reopen(blobs["project.json"].decode("utf8"))
    require(status=="sources unavailable","Unsupported polygon evidence runtime")
    s=p["snapshot"];r=s["result"];meta=r["metadata"]
    evidence=dict(mode=p["mode"],snapshot=s,reviews=p["reviews"])
    if p.get("history"):evidence["history"]=p["history"]
    require(doc(blobs["evidence.json"])==evidence,"Polygon project and evidence disagree")
    require(blobs["report.md"]==markdown(p).encode("utf8"),"Polygon Markdown differs from sealed project")
    require(m["snapshot_sha256"]==s["sha256"] and m["project_sha256"]==p["sha256"] and m["sources"]==meta["sources"]
            and m["project_scope"]=="all_cases" and m["original_source_file_bytes_included"] is False,
            "Polygon manifest/project binding mismatch")
    if "qgis_project" in m:require(m["qgis_project"]=="review.qgs","Unexpected QGIS project reference")
    scope=m["gis_export_scope"];require(scope in ("all","filtered"),"Invalid GIS scope")
    membership={slot:{uid:c for c in r["cases"] for uid in c["members"][slot]} for slot in ("alkis","osm")}
    case_by_id={c["id"]:c for c in r["cases"]}
    byslot={"alkis":{},"osm":{}};slotmap={"primary":"alkis","comparison":"osm"};case_ids=set()
    aoi=(meta.get("aoi") or {}).get("sha256","")
    for f in rows(blobs["gis/review-features.csv"],REVIEW_COLUMNS):
        slot=slotmap.get(f["source_role"]);uid=f["feature_uid"]
        require(slot in byslot and uid not in byslot[slot] and uid in membership[slot],"Unexpected or duplicate CSV feature UID")
        c=membership[slot][uid];rev=p["reviews"].get(c["id"],{})
        require(f["case_id"]==c["id"] and f["relation"]==c["relation"] and f["warnings"]==";".join(c["warnings"])
                and f["snapshot_sha256"]==s["sha256"] and f["aoi_sha256"]==aoi and f["export_scope"]==scope
                and f["review_state"]==rev.get("state","") and f["review_note"]==sanitize_csv_cell(rev.get("note",""))
                and f["source_layer"]==sanitize_csv_cell(meta["sources"][slot]["layer"])
                and f["source_crs"]==sanitize_csv_cell(meta["sources"][slot]["source_crs"])
                and f["case_crosses_aoi_boundary"]==str(int("crosses_aoi_boundary" in c["warnings"]))
                and f["crosses_aoi_boundary"] in ("0","1") and int(f["crosses_aoi_boundary"])<=int(f["case_crosses_aoi_boundary"]),
                "CSV feature/project evidence mismatch")
        byslot[slot][uid]=f;case_ids.add(c["id"])
    if scope=="all":require(case_ids==set(case_by_id),"All-case GIS export is incomplete")
    for slot in byslot:
        require(set(byslot[slot])=={uid for uid,c in membership[slot].items() if c["id"] in case_ids},
                "Filtered case membership is incomplete")
    expected={};excluded=Counter()
    for e in r["intersections"]:
        a,b=e["alkis"],e["osm"];ia=a in byslot["alkis"];ib=b in byslot["osm"]
        if ia and ib:expected[(a,b)]=e
        elif ia or ib:excluded["all"]+=1;excluded["accepted" if e["accepted"] else "below"]+=1
    seen=set()
    for f in rows(blobs["gis/candidate-pairs.csv"],PAIR_COLUMNS):
        key=(f["primary_feature_uid"],f["comparison_feature_uid"]);require(key in expected and key not in seen,"CSV candidate pair outside closed GIS scope")
        seen.add(key);e=expected[key];pa,co=byslot["alkis"][key[0]],byslot["osm"][key[1]]
        require(f["primary_case_id"]==pa["case_id"] and f["comparison_case_id"]==co["case_id"] and f["same_case"]==str(int(pa["case_id"]==co["case_id"]))
                and f["primary_relation"]==pa["relation"] and f["comparison_relation"]==co["relation"]
                and f["primary_review_state"]==pa["review_state"] and f["comparison_review_state"]==co["review_state"]
                and f["primary_native_source_id"]==pa["native_source_id"] and f["comparison_native_source_id"]==co["native_source_id"]
                and f["pair_relation"]==e["relation"] and f["threshold_accepted"]==str(int(e["accepted"]))
                and f["snapshot_sha256"]==s["sha256"] and f["aoi_sha256"]==aoi and f["export_scope"]==scope,
                "CSV candidate/project relation mismatch")
        for fk,ek in (("intersection_m2","intersection_m2"),("primary_area_m2","alkis_m2"),("comparison_area_m2","osm_m2"),
                      ("primary_overlap_ratio","alkis_overlap_ratio"),("comparison_overlap_ratio","osm_overlap_ratio"),("iou","iou")):
            require(float(f[fk])==e[ek],"CSV candidate metric differs from saved evidence")
    require(seen==set(expected),"CSV candidate pairs missing")
    accepted=sum(bool(e["accepted"]) for e in expected.values())
    counts=dict(export_scope=scope,cases=len(case_ids),primary_features=len(byslot["alkis"]),comparison_features=len(byslot["osm"]),
                intersecting_pairs=len(expected),threshold_candidate_pairs=accepted,below_threshold_pairs=len(expected)-accepted,
                excluded_cross_scope_pairs=excluded["all"],excluded_cross_scope_threshold_pairs=excluded["accepted"],
                excluded_cross_scope_below_threshold_pairs=excluded["below"],has_aoi=bool(aoi))
    require(counts==m["gis_counts"],"GIS count/manifest mismatch")
    return result("polygon-review-bundle/1",s["sha256"],n,"polygon",
        raw_sources([(role,meta["sources"][slot]["fingerprint"],"original_bytes") for role,slot in (("primary","alkis"),("comparison","osm"))]),
        {"all_cases":len(r["cases"]),"gis_cases":len(case_ids),"gis_scope":scope,"qgis":bool(m.get("qgis_project"))},
        ["member_hashes","project_binding","csv_closure"],"polygon_candidates",config=meta["configuration"]["rule"])

def controlled(blobs,m,n):
    raw=blobs["evidence/reconciliation.json"];r=doc(raw);ctrl=r["controlled_benchmark"]
    sealed(r,"grid-cross-scale-reconciliation/1")
    require(ctrl["mode"]=="same_source_controlled_published_support" and m["workflow"]=="controlled-grid-redistribution"
            and m["raw_inputs_included"] is False and m["result_sha256"]==r["sha256"] and m["evidence_sha256"]==sha(raw),
            "Controlled evidence identity or manifest mismatch")
    pj=doc(blobs["project.json"])
    require(pj=={"schema":"grid-research-project/1","evidence":raw.decode("utf8"),"evidence_bytes_sha256":sha(raw)},
            "Controlled project/evidence mismatch")
    require(set(ctrl["artifact_sha256"])=={"allocation_json","observation_csv","paired_json","source_geojson","target_geojson"}
            and all(sha(blobs[ARTIFACTS[k]])==v for k,v in ctrl["artifact_sha256"].items()),"Controlled artifact binding mismatch")
    allocation=doc(blobs["evidence/allocation.json"]);paired=doc(blobs["evidence/paired-validation.json"])
    sealed(allocation,"raster-weighted-area-comparison/1");sealed(paired,"paired-allocation-observation-validation/1")
    require(allocation["sha256"]==ctrl["allocation_sha256"] and paired["sha256"]==ctrl["paired_validation_sha256"]
            and paired["allocation_sha256"]==allocation["sha256"] and paired["config"]["relationship"]=="same_source"
            and paired["has_observations"] is True and paired["pair_sample_sha256"]==ctrl["pair_sample_sha256"]
            and paired["source_raw_sha256"]==ctrl["derived_source_sha256"] and paired["target_raw_sha256"]==ctrl["derived_target_sha256"] and paired["observation_raw_sha256"]==ctrl["derived_observation_sha256"]
            and paired["ancillary_raw_sha256"]==ctrl["raster_raw_sha256"]
            and ctrl["derived_source_sha256"]==sha(blobs[ARTIFACTS["source_geojson"]])
            and ctrl["derived_target_sha256"]==sha(blobs[ARTIFACTS["target_geojson"]])
            and ctrl["derived_observation_sha256"]==sha(blobs[ARTIFACTS["observation_csv"]])
            and r["paired_import"]["relationship"]=="same_source"
            and r["paired_import"]["evidence_sha256"]==paired["sha256"]
            and r["paired_import"]["evidence_raw_sha256"]==sha(blobs["evidence/paired-validation.json"])
            and r["paired_import"]["pair_sample_sha256"]==paired["pair_sample_sha256"],"Controlled allocation/paired evidence mismatch")
    sources={"fine":source_record(r["fine_csv_bytes_sha256"],r.get("fine_preclip")),
             "coarse":source_record(r["coarse_binding"]["csv_bytes_sha256"],r["coarse_binding"].get("preclip")) if r.get("coarse_binding") else None,
             "weight":{"original_geotiff_sha256":ctrl["raster_raw_sha256"]}}
    stages=[("grid_reconstruction",r["fine_binding"]["reconstruction_sha256"]),("controlled_source_and_target",ctrl["derived_source_sha256"]),
            ("uniform_and_raster_weighted_allocation",ctrl["allocation_sha256"]),("same_source_paired_validation",ctrl["paired_validation_sha256"]),
            ("cross_scale_reconciliation",r["sha256"])]
    require(m["inputs"]==sources and m["parameters"]=={k:r[k] for k in ("fine_config","fine_mapping","coarse_config","agreement")}
            and m["raster_config"]==ctrl["raster_config"] and m["totals"]==r["totals"] and m["balance"]==ctrl["balance"]
            and m["metrics"]==r["paired_import"]["full_metrics"] and m["limitations"]==r["limitations"]+ctrl["limitations"]
            and m["stages"]==[dict(step=k,status="computed",fingerprint=v) for k,v in stages],
            "Controlled sources/parameters/stages mismatch")
    rt=m["runtime"]
    require(type(rt) is dict and set(rt)=={"python","packages","code_sha256"} and type(rt["packages"]) is dict
            and type(rt["code_sha256"]) is dict and bool(rt["code_sha256"]),"Missing recorded runtime provenance")
    for h in rt["code_sha256"].values():fingerprint(h)
    refs=raw_sources([(k,v["original_archive_or_csv_sha256"],"original_bytes") for k,v in sources.items() if k in ("fine","coarse") and v]+
                     [("weight",ctrl["raster_raw_sha256"],"original_bytes")])
    summary=result("research-workflow-bundle/1",r["sha256"],n,"grid",refs,
                   {"expected":r["totals"]["expected"],"published":r["totals"]["published"]},
                   ["member_hashes","project_binding","controlled_links"],"same_source",config={"agreement":r["agreement"],"raster":ctrl["raster_config"]},
                   runtime={"python":rt["python"],"packages":rt["packages"],"code_hashes":len(rt["code_sha256"])})
    return summary,r,sha(raw)

def chain(blobs,m,n,budget):
    ch=doc(blobs["chain.json"]);sealed(ch,"research-workflow-chain/1")
    require(m["chain_sha256"]==ch["sha256"] and m["raw_inputs_included"] is False
            and len(ch["parents"])==2 and m["parent_hashes"]==[p["sha256"] for p in ch["parents"]],
            "Chain manifest link mismatch")
    ps=[];summaries=[]
    for label,info in zip(("A","B"),ch["parents"]):
        sc,b,p,k=archive(blobs["parents/"+label+".zip"],budget)
        require(sc=="research-workflow-bundle/1","Chain parent is not controlled research bundle")
        summary,r,raw_hash=controlled(b,p,k);summaries.append(summary);ps.append(r)
        ctrl=r["controlled_benchmark"]
        require(info=={"label":label,"sha256":r["sha256"],"evidence_bytes_sha256":raw_hash,
                       "weight_sha256":ctrl["raster_raw_sha256"],"weight_config":ctrl["raster_config"],
                       "derived_target_sha256":ctrl["derived_target_sha256"],"paired_validation_sha256":ctrl["paired_validation_sha256"]},
                "Chain parent fingerprint or parameters mismatch")
    support_keys=("fine_binding","fine_csv_bytes_sha256","fine_config","fine_mapping","coarse_config","coarse_binding","agreement","native_crs","native_scope_bounds","totals")
    require(all(ch["support"][k]==ps[0][k]==ps[1][k] for k in support_keys) and ch["support"]["fine_preclip"]==ps[0].get("fine_preclip")==ps[1].get("fine_preclip"),"Chain parent support differs")
    for key in ("derived_source_sha256","derived_target_sha256","derived_observation_sha256","pair_sample_sha256"):
        require(ps[0]["controlled_benchmark"][key]==ps[1]["controlled_benchmark"][key],"Different controlled parent sample")
    for parent in ps:
        slots=[{k:c[k] for k in ("grid_column","grid_row","native_bounds_xy","coarse_key","stable_id","publication_state","published_value")}|
               {"slot_id":f"cell:{c['grid_column']}/{c['grid_row']}"} for c in parent["cells"]]
        require(ch["support"]["slots"]==slots,"Chain lattice support differs")
    scenario=doc(blobs["scenario/evidence.json"]);sealed(scenario,"research-scenario-comparison/1")
    require(scenario==ch["scenario"] and scenario["config"]["reference"]["relationship"]=="same_source"
            and scenario["inputs"]["scenario_csv_sha256"]==sha(blobs["derived/scenarios.csv"])
            and scenario["inputs"]["reference_csv_sha256"]==sha(blobs["derived/reference.csv"]),"Chain scenario or input binding mismatch")
    if ch["interval"] is not None:
        require(INTERVAL<=set(blobs),"Chain interval members missing")
        interval=doc(blobs["interval/evidence.json"]);sealed(interval,"research-interval-diagnostics/1")
        require(interval==ch["interval"] and interval["config"]["kind"]=="sensitivity_range" and interval["config"]["nominal"] is None
                and interval["config"]["reference"] is None and interval["inputs"]["interval_csv_sha256"]==sha(blobs["derived/ranges.csv"])
                and interval["inputs"]["reference_csv_sha256"] is None,"Chain interval binding/semantics mismatch")
    else:require(not INTERVAL&set(blobs),"Unexpected interval members")
    refs=[]
    for label,s in zip(("A","B"),summaries):
        for x in s["originals"]:
            row={**x,"label":x["label"] if x["label"]!="weight" else "weight_"+label}
            if row not in refs:refs.append(row)
    return result("research-chain-archive/1",ch["sha256"],n+sum(s["verified_members"] for s in summaries),"grid",refs,
                  {"expected":ch["support"]["totals"]["expected"],"published":ch["support"]["totals"]["published"],
                   "parents":2,"sensitivity":ch["interval"] is not None},
                  ["member_hashes","parent_links","controlled_links","scenario_interval_links"],"same_source",config={"agreement":ch["support"]["agreement"]},
                  runtime={"parents":[s["runtime"] for s in summaries]})

def result(schema,seal,n,route,originals,summary,checks,meaning,config=None,runtime=None):
    return {"schema":schema,"identity_sha256":fingerprint(seal),"verified_members":n,"destination":route,
            "originals":originals,"summary":summary,"checks":checks,"meaning":meaning,
            "config":config,"runtime":runtime,"originals_replayed":False,"authenticity_verified":False}

def json_record(value):
    schema=value.get("schema",value.get("version"))
    if schema=="gis-workbench/1":
        from project_workbench import reopen_manifest
        p=reopen_manifest(value);runs=p["runs"];known={s["sha256"]:s["role"] for s in p["sources"]}
        for run in runs:
            for role,h in zip(("point" if run["task"]=="point" else "polygon","polygon"),run["sources"]):
                known.setdefault(h,role)
        return result(schema,p["sha256"],0,"workbench",raw_sources([(role,h,"original_bytes") for h,role in known.items()]),
                      {"runs":len(runs),"replayable_point_runs":sum("experiment" in r for r in runs)},
                      ["project_seal","workbench_bindings"],"polygon_candidates")
    if schema=="point-experiment-handoff/1":
        from project_experiment import validate
        p=validate(value);return result(schema,p["sha256"],0,"workbench",
            raw_sources([(k,v,"original_bytes") for k,v in zip(("point","polygon"),p["sources"])]),
            {"points":len(p["categories"]),"standalone":True},["project_seal","workbench_bindings"],"polygon_candidates",
            config=p["review_project"]["config"],runtime=p["runtime"])
    if schema=="generic-project/1":
        p,status=reopen(json.dumps(value,ensure_ascii=False));require(status=="sources unavailable","Unsupported polygon project version")
        m=p["snapshot"]["result"]["metadata"];return result(schema,p["snapshot"]["sha256"],0,"polygon",
            raw_sources([(k,m["sources"][slot]["fingerprint"],"original_bytes") for k,slot in (("primary","alkis"),("comparison","osm"))]),
            {"all_cases":len(p["snapshot"]["result"]["cases"])},["project_seal","project_binding"],"polygon_candidates",config=m["configuration"]["rule"])
    if schema=="gis-review-project/1":
        from generic_review_project import _parse_project,_config,_names
        p=_parse_project(json.dumps(value,ensure_ascii=False));_config(p["mode"],p["config"]);_names(p["names"])
        return result(schema,p["sha256"],0,p["mode"],
            raw_sources([(k,v["sha256"],"canonical_collection") for k,v in p["source_summary"].items()]),
            {"mode":p["mode"],"source_mode":p["source_mode"]},["project_seal"],"point_or_area",config=p["config"])
    if schema=="polygon-version-review/1":
        sealed(value,schema,hash_fn=digest)
        require(set(value)=={"schema","previous_project_sha256","previous_snapshot_sha256","current_snapshot_sha256","previous_sources","current_sources","method_sha256","stable_id_fields","same_coverage_declared","source_versions_changed","current_counts","previous_only_counts","rows","limits","sha256"} and value["same_coverage_declared"] is True,"Version report fields or declaration differ")
        rows_=value["rows"];require(type(rows_) is list and len(rows_)<=20000,"Invalid version rows")
        curr=Counter();prev=Counter();seen=set()
        for row in rows_:
            require(type(row) is dict and set(row)=={"status","current_case","previous_cases","reason","current_members","previous_members","previous_reviews","current_evidence_hashes","previous_evidence_hashes"},"Invalid version row")
            st=row["status"];cid=row["current_case"]
            pc=row["previous_cases"]
            require(type(pc) is list and all(isinstance(k,str) for k in pc) and len(pc)==len(set(pc))
                    and set(row["previous_members"])==set(pc) and set(row["previous_evidence_hashes"])==set(pc),"Version predecessor membership/hash mismatch")
            def member_set(members):
                require(type(members) is list and all(type(k) is list and len(k)==2 and k[0] in ("alkis","osm") and isinstance(k[1],str) for k in members),"Invalid version stable member")
                ks={tuple(k) for k in members};require(len(ks)==len(members),"Duplicate version stable member");return ks
            current_members=member_set(row["current_members"])
            old_members={k:member_set(row["previous_members"][k]) for k in pc}
            def hash_set(h):
                require(type(h) is dict and set(h)=={"geometry","mapped_attributes","candidate_evidence","attribute_evidence"},"Invalid version evidence references")
                for v in h.values():fingerprint(v)
            for h in row["previous_evidence_hashes"].values():hash_set(h)
            if cid is None:require(not current_members and row["current_evidence_hashes"] is None,"Previous-only row has current evidence")
            else:hash_set(row["current_evidence_hashes"]);require(bool(current_members),"Empty current version membership")
            if st in ("changed","unchanged"):
                require(len(pc)==1 and old_members[pc[0]]==current_members,"Matched version membership differs")
                before=row["previous_evidence_hashes"][pc[0]];after=row["current_evidence_hashes"]
                differences={k for k in before if before[k]!=after[k]}
                require((bool(differences) if st=="changed" else not differences)
                        and set(row["reason"])==(differences if differences else {"same_review_evidence"}),"Version evidence hashes disagree with status")
            if st=="new":require(not pc,"New version row has predecessor")
            if st=="disappeared":require(len(pc)==1 and cid is None,"Invalid disappeared version row")
            require(st in ("new","changed","unchanged","incomparable","disappeared"),"Unknown version classification")
            if cid is None:require(st in ("disappeared","incomparable"),"Invalid previous-only classification");prev[st]+=1
            else:
                require(isinstance(cid,str) and cid not in seen and st!="disappeared","Invalid duplicate version case");seen.add(cid);curr[st]+=1
            for r in row["previous_reviews"]:require(r["snapshot"]==value["previous_snapshot_sha256"] and r["case"] in row["previous_cases"],"Previous note binding mismatch")
        require(value["current_counts"]=={k:curr[k] for k in ("new","changed","unchanged","incomparable")}
                and value["previous_only_counts"]=={k:prev[k] for k in ("disappeared","incomparable")},"Version counts mismatch")
        for k in ("previous_snapshot_sha256","current_snapshot_sha256","previous_project_sha256","method_sha256"):fingerprint(value[k])
        refs=raw_sources([(version+"_"+role,value[version+"_sources"][slot]["fingerprint"],"original_bytes") for version in ("previous","current") for role,slot in (("primary","alkis"),("comparison","osm"))])
        return result(schema,value["sha256"],0,"version",refs,{"current_cases":len(seen),"previous_only":sum(prev.values())},
                      ["project_seal","version_counts"],"version",config={k:value[k] for k in ("stable_id_fields","previous_project_sha256","previous_snapshot_sha256","current_snapshot_sha256","method_sha256")})
    raise ValueError("Unsupported standalone JSON evidence schema/version")

def _check(raw, project_download=False):
    require(isinstance(raw,bytes) and 0<len(raw)<=MAX_UPLOAD,"Choose a supported ZIP or JSON file up to 64 MiB")
    if raw.startswith(b"PK"):
        budget=[MAX_EXPANDED];schema,blobs,m,n=archive(raw,budget)
        if schema=="polygon-review-bundle/1":out=polygon(blobs,m,n)
        elif schema=="research-workflow-bundle/1":out=controlled(blobs,m,n)[0]
        else:out=chain(blobs,m,n,budget)
    else:out=json_record(doc(raw))
    if project_download:
        require(raw.startswith(b"PK") and schema=="polygon-review-bundle/1","Verified polygon ZIP required for project download")
        return blobs["project.json"]
    out["received_bytes_sha256"]=sha(raw)
    return out

def check(raw, *, project_download=False):
    try:
        return _check(raw, project_download)
    except (csv.Error,KeyError,TypeError,AttributeError,IndexError,RecursionError,OverflowError,UnicodeError) as exc:
        raise ValueError("Malformed evidence structure or unsupported schema") from exc
