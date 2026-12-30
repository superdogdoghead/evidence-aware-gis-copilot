"""One exact-source, two-version review comparison; no entity matching or decision transfer."""
from collections import Counter, defaultdict
from copy import deepcopy
import base64
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely import normalize, to_wkb
from generic_foundation import canonical, digest, ROLES
from generic_snapshot import reopen, require, seal
import engine

SCHEMA="polygon-version-review/1"
LIMIT=16*1024*1024
SLOTS=tuple(ROLES.values())
STATUSES=("new","changed","unchanged","incomparable","disappeared")


def method(snapshot):
    """Only remove bindings known to change solely with the source fingerprint."""
    m=snapshot["result"]["metadata"]
    cfg=deepcopy(m["configuration"])
    for row in cfg["mapping"]["mappings"]:
        row.pop("revision")
        for role in ROLES:row[role].pop("fingerprint")
    return {"objective":snapshot["objective"],"implementation":snapshot["implementation"],
            **{k:m[k] for k in ("algorithm","analysis_crs","roles","parser","registry","unit_table","conversion_basis","weak_iou_below")},
            "sources":{slot:{k:m["sources"][slot][k] for k in ("layer","format","version","source_crs")} for slot in SLOTS},
            "configuration":cfg}


def source_index(bundles, fields):
    """Explicit property key, not positional feature ID or guessed equivalence."""
    require(type(fields) is dict and set(fields)==set(ROLES),"Declare one stable ID property per source role")
    ids={};features={};types={}
    for role,slot in ROLES.items():
        field=fields[role]
        ds,native=bundles[slot]
        require(ds["format"]=="GeoJSON","Version review currently supports GeoJSON only")
        require(isinstance(field,str) and field and field in {f["name"] for f in ds["fields"]},
                f"Stable ID property absent: {role}")
        ids[slot]={};features[slot]={};kinds=set()
        for f in ds["features"]:
            value=f["attributes"].get(field)
            # Float, boolean, missing/blank/nested and normalized numeric strings
            # are NOT silently converted into identity.
            require(type(value) in (str,int) and (type(value) is int or (value.strip() and value==value.strip())),
                    f"Missing or invalid stable ID: {role}")
            require(len(str(value))<=256,f"Stable ID exceeds 256 characters: {role}")
            kind=type(value).__name__;kinds.add(kind)
            key=canonical([kind,value])
            require(key not in features[slot],f"Duplicate stable ID: {role}")
            require(f["geometry_status"]=="valid" and native.get(f["key"]) is not None,
                    f"Invalid or empty geometry; repair separately before version review: {role}")
            ids[slot][f["key"]]=key
            features[slot][key]=(f,native[f["key"]])
        require(len(kinds)==1,f"Stable IDs must have one consistent text/integer type: {role}")
        types[slot]=next(iter(kinds))
    return ids,features,types


def signatures(snapshot,bundles,fields):
    ids,features,types=source_index(bundles,fields)
    result=snapshot["result"];cfg=result["metadata"]["configuration"]
    # A projection rejection is not a version disappearance.
    require(not any(om.get("shared_projection",0) for om in result["summary"]["omissions"].values()),
            "Projection rejected geometry; version review is not comparable")
    cases={};owner={};members={};facts=defaultdict(list);edges=defaultdict(list)
    roleattrs={slot:sorted({r[role]["field"] for r in cfg["mapping"]["mappings"]}) for role,slot in ROLES.items()}
    for c in result["cases"]:
        keys=frozenset((slot,ids[slot][uid]) for slot in SLOTS for uid in c["members"][slot])
        members[c["id"]]=keys
        for key in keys:owner[key]=c["id"]
    for fact in result["facts"]:
        # ID and revision digests bind the *version*; compare the actual observations,
        # parser/evaluation outputs and conditional semantics after exact method gate.
        row=deepcopy({k:v for k,v in fact.items() if k not in ("case_id","binding","revision","evidence_id")})
        if "registry_execution" in row:row["registry_execution"].pop("authorized_by")
        facts[fact["case_id"]].append(row)
    for edge in result["intersections"]:
        a,b=((slot,ids[slot][edge[slot]]) for slot in SLOTS)
        record={**edge,"alkis":a[1],"osm":b[1]}
        for cid in {owner[a],owner[b]}:edges[cid].append(record)
    for c in result["cases"]:
        cid=c["id"];keys=members[cid];geom=[];attrs=[]
        for slot,key in sorted(keys):
            f,g=features[slot][key]
            geom.append([slot,key,hashlib.sha256(to_wkb(normalize(g),byte_order=1,output_dimension=2)).hexdigest()])
            attrs.append([slot,key,{field:[field in f["attributes"],f["attributes"].get(field)] for field in roleattrs[slot]}])
        cases[cid]={"membership":keys,"geometry":digest(geom),"mapped_attributes":digest(attrs),
                    "candidate_evidence":digest({"relation":c["relation"],"warnings":sorted(c["warnings"]),"edges":sorted(edges[cid],key=canonical)}),
                    "attribute_evidence":digest(sorted(facts[cid],key=canonical))}
    return cases,owner,features,types


def comparison(old_project,old_bundles,current,current_bundles,fields,same_coverage):
    require(same_coverage is True,"Declare same coverage and role-specific stable IDs first")
    require(method(old_project["snapshot"])==method(current),
            "Incompatible configuration: objective, CRS, thresholds, scope, AOI or field mappings changed")
    old_sources=old_project["snapshot"]["result"]["metadata"]["sources"]
    new_sources=current["result"]["metadata"]["sources"]
    for slot,other in (("alkis","osm"),("osm","alkis")):
        require(not (new_sources[slot]["fingerprint"]==old_sources[other]["fingerprint"] and old_sources[slot]["fingerprint"]!=old_sources[other]["fingerprint"]),
                "Previous source appears in the opposite role; version comparison refused")
    old,oo,of,ot=signatures(old_project["snapshot"],old_bundles,fields)
    new,no,nf,nt=signatures(current,current_bundles,fields)
    require(ot==nt,"Stable ID type changed between versions")
    require(len(old)+len(new)<=20000,"Version review exceeds 20,000 total cases; use a smaller region")
    result=[];used=set();report_bytes=0;member_refs=0
    by_signature={c["membership"]:cid for cid,c in old.items()}
    def record(status,cid,old_ids,reason):
        nonlocal report_bytes,member_refs
        old_ids=sorted(old_ids)
        member_refs+=sum(len(old[x]["membership"]) for x in old_ids)+(len(new[cid]["membership"]) if cid else 0)
        require(member_refs<=100000,"Too many repeated version member references; reduce region")
        row=dict(status=status,current_case=cid,previous_cases=old_ids,reason=reason,
            current_members=[] if cid is None else [list(x) for x in sorted(new[cid]["membership"])],
            previous_members={x:[list(k) for k in sorted(old[x]["membership"])] for x in old_ids},
            previous_reviews=[old_project["reviews"][x] for x in old_ids if x in old_project["reviews"]],
            current_evidence_hashes=None if cid is None else {k:v for k,v in new[cid].items() if k!="membership"},
            previous_evidence_hashes={x:{k:v for k,v in old[x].items() if k!="membership"} for x in old_ids})
        report_bytes+=len(canonical(row).encode())
        require(report_bytes<=14*1024*1024,"Version evidence exceeds local report limit; reduce region")
        result.append(row)
    for cid,c in new.items():
        keys=c["membership"];oc=by_signature.get(keys)
        related={oo[key] for key in keys if key in oo}
        used.update(related)
        if oc is not None:
            diffs=[k for k in ("geometry","mapped_attributes","candidate_evidence","attribute_evidence") if old[oc][k]!=c[k]]
            record("changed" if diffs else "unchanged",cid,[oc],diffs or ["same_review_evidence"])
        elif related:
            record("incomparable",cid,related,["membership_changed"])
        elif any(key in of[slot] for slot,key in keys):
            record("incomparable",cid,[],["entered_scope"])
        else:
            record("new",cid,[],["stable_ids_not_in_previous_source"])
    for cid,c in old.items():
        if cid in used:continue
        keys=c["membership"]
        # Never call existing but no-longer-admitted source records disappeared.
        if any(key in nf[slot] for slot,key in keys):
            record("incomparable",None,[cid],["left_scope"])
        else:
            record("disappeared",None,[cid],["stable_ids_not_in_current_source"])
    counts=Counter(r["status"] for r in result if r["current_case"] is not None)
    old_only=Counter(r["status"] for r in result if r["current_case"] is None)
    require(sum(counts.values())==len(new),"Version queue does not cover every current case")
    require({x for r in result for x in r["previous_cases"]}==set(old),"Version queue does not cover previous cases")
    return seal(dict(schema=SCHEMA,previous_project_sha256=old_project["sha256"],
        previous_snapshot_sha256=old_project["snapshot"]["sha256"],current_snapshot_sha256=current["sha256"],
        previous_sources=old_project["snapshot"]["result"]["metadata"]["sources"],
        current_sources=current["result"]["metadata"]["sources"],method_sha256=digest(method(current)),
        stable_id_fields=fields,same_coverage_declared=True,source_versions_changed=any(
            old_project["snapshot"]["result"]["metadata"]["sources"][s]["fingerprint"]!=current["result"]["metadata"]["sources"][s]["fingerprint"] for s in SLOTS),
        current_counts={k:counts[k] for k in STATUSES if k!="disappeared"},
        previous_only_counts={"disappeared":old_only["disappeared"],"incomparable":old_only["incomparable"]},rows=result,
        limits=["Stable record ID declaration is not verified real-world entity identity.",
                "Exact relevant geometry, mapped observations and incident candidate evidence; unrelated attributes not compared.",
                "New/disappeared means records absent from the corresponding source, not physical change or true omissions.",
                "Split/merge or changed scope membership is not comparable. No review decision is transferred.",
                "Unchanged is not approved or accurate. Previous notes are read-only references."]))


def evaluate(current,bundles,data):
    require(type(data) is dict and set(data)=={"snapshot","previous_project","previous_sources","stable_id_fields","same_coverage","expected_report"},
            "Invalid version review request")
    require(current and data["snapshot"]==current["sha256"],"Stale version review snapshot")
    old,status=reopen(data["previous_project"])
    require(status=="sources unavailable","Unsupported previous project")
    source=data["previous_sources"];require(type(source) is dict and set(source)==set(SLOTS),"Provide exact previous GeoJSON sources")
    with TemporaryDirectory(prefix="version-review-") as folder:
        old_bundles={}
        for slot in SLOTS:
            m=old["snapshot"]["result"]["metadata"]["sources"][slot]
            require(m["format"]=="GeoJSON" and m["layer"]=="Features","Previous version must be GeoJSON")
            raw=base64.b64decode(source[slot],validate=True)
            require(0<len(raw)<=LIMIT and hashlib.sha256(raw).hexdigest()==m["fingerprint"],"Previous source mismatch: "+slot)
            path=Path(folder)/(slot+".geojson");path.write_bytes(raw)
            old_bundles[slot]=engine.load_layer(path,path.name,m["layer"],m["source_crs"] if m["source_crs"].startswith("EPSG:") else None)
        old,status=reopen(data["previous_project"],old_bundles)
        require(status=="current","Previous source or computation mismatch")
        report=comparison(old,old_bundles,current,bundles,data["stable_id_fields"],data["same_coverage"])
        expected=data["expected_report"]
        if expected is not None:
            require(type(expected)is str and canonical(json.loads(expected))==canonical(report),"Saved version report differs; recheck exact files and declarations")
        require(len(canonical(report).encode())<16*1024*1024,"Version report exceeds 16 MiB; use smaller regional comparison")
        return report
