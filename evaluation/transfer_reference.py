"""Independent same-source public NYC attribute consistency / delivery audit.
No holdout attributes are passed to transfer input. This is not field-survey truth.
"""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def sample_payload(folder):
    point=folder/"building-points.geojson";target=folder/"building-polygons-withheld.geojson"
    p=json.loads(point.read_text(encoding="utf8"));g=json.loads(target.read_text(encoding="utf8"))
    return {"point_collection":p,"polygon_collection":g,"point_crs":None,"polygon_crs":None,"radius_m":0,
            "point_semantics":"representative","field":"CONSTRUCTION_YEAR","field_type":"numeric",
            "source_identity_field":"DOITT_ID","target_identity_field":"DOITT_ID","output_field":"reviewed_year",
            "declaration":{"spatial_object":"NYC OTI BUILDING_P mapped representative building point to BUILDING footprint, same producer",
                           "meaning":"Recorded year construction completed; 0 or NULL unknown; sample contains no 0 or NULL values",
                           "unit":"Calendar year","time":"Same bounded NYC OTI published source snapshot; no independent measurement",
                           "compatible":True}}

def verify(audit,delivery,folder):
    payload=sample_payload(folder)
    p=payload["point_collection"]["features"];g=payload["polygon_collection"]["features"]
    holdout=json.loads((folder/"polygon-year-holdout.json").read_text(encoding="utf8"))
    assert all("CONSTRUCTION_YEAR" not in f["properties"] for f in g)
    assert all(type(f["properties"]["CONSTRUCTION_YEAR"]) in (int,float) and f["properties"]["CONSTRUCTION_YEAR"]>0 for f in p)
    shapes=[shape(f["geometry"]) for f in g];direct=[[] for _ in g];outside=0;mono=0;match_id=0;mismatch_id=0
    for point in p:
        q=shape(point["geometry"]);owners=[i for i,polygon in enumerate(shapes) if polygon.covers(q)]
        if len(owners)==1 and shapes[owners[0]].contains(q):
            i=owners[0];direct[i].append(point);mono+=1
            if type(point["properties"]["DOITT_ID"]) is type(g[i]["properties"]["DOITT_ID"]) and point["properties"]["DOITT_ID"]==g[i]["properties"]["DOITT_ID"]: match_id+=1
            else:mismatch_id+=1
        elif not owners:outside+=1
    assert (mono,match_id,mismatch_id,outside)==(34,33,1,9)
    expected={}
    for i,features in enumerate(direct):
        target=g[i]["properties"]["DOITT_ID"]
        if not features:expected[str(target)]="unresolved"
        elif any(type(f["properties"]["DOITT_ID"]) is not type(target) or f["properties"]["DOITT_ID"]!=target for f in features):expected[str(target)]="blocked_direct"
        elif len(features)==1:expected[str(target)]="proposal_unique"
        else:expected[str(target)]="proposal_agreement"
    actual={str(row["properties"]["DOITT_ID"]):row["status"] for row in audit["targets"]}
    assert actual==expected,(actual,expected)
    assert len(p)==43 and len(g)==39 and list(expected.values()).count("proposal_unique")==32
    # Compare every original target property and native geometry, including unresolved null values.
    geo=delivery["geojson"];decisions=delivery["evidence"]["review"]["decisions"]
    assert len(geo["features"])==len(g)==len(decisions)
    assigned=[];unresolved=[]
    for src,out,target,decision in zip(g,geo["features"],audit["targets"],decisions,strict=True):
        assert src["geometry"]==out["geometry"] and src.get("id")==out.get("id")
        assert {k:v for k,v in out["properties"].items() if k!="reviewed_year"}==src["properties"]
        nid=str(src["properties"]["DOITT_ID"]);assert decision["target_key"]==target["target_key"]
        value=out["properties"]["reviewed_year"]
        if expected[nid]=="proposal_unique":
            assert decision["action"]=="accept_proposal" and value==holdout[nid]
            assigned.append(nid)
        else:
            assert decision["action"]=="unresolved" and value is None
            unresolved.append(nid)
    assert len(assigned)==32 and len(unresolved)==7
    rows=list(csv.DictReader(io.StringIO(delivery["csv"])))
    assert {row["target_key"] for row in rows}=={row["target_key"] for row in audit["targets"]}
    assert all(row["audit_sha256"]==audit["sha256"] and row["decision_sha256"]==delivery["decision_sha256"] for row in rows)
    return {"points":43,"target_polygons":39,"unique_interior_points":mono,"same_stable_id":match_id,"different_stable_id":mismatch_id,"outside":outside,
            "accepted":len(assigned),"unresolved":len(unresolved),"same_source_holdout_equal":len(assigned),"holdout_is_not_ground_truth":True,
            "identity_conflict_target":next(k for k,v in expected.items() if v=="blocked_direct"),"audit_sha256":audit["sha256"],"decision_sha256":delivery["decision_sha256"],
            "geojson_sha256":delivery["geojson_sha256"],"csv_rows":len(rows),"source_sha256":{n:hashlib.sha256((folder/n).read_bytes()).hexdigest() for n in ("building-points.geojson","building-polygons-withheld.geojson","polygon-year-holdout.json")}}

def main():
    out=Path(sys.argv[1]).resolve();folder=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
    from generic_attribute_transfer import audit_attribute_transfer,review_attribute_transfer,deliver_attribute_transfer,reopen_attribute_transfer
    audit=audit_attribute_transfer(**sample_payload(folder))
    decisions=[{"target_key":row["target_key"],"action":"accept_proposal" if row["status"]=="proposal_unique" else "unresolved","reason":"Explicit controlled same-source test decision" if row["status"]=="proposal_unique" else "No eligible direct identity-consistent evidence"} for row in audit["targets"]]
    review=review_attribute_transfer(audit,decisions,audit["sha256"])
    delivered=deliver_attribute_transfer(audit,review,True)
    result=verify(audit,delivered,folder)
    restored=reopen_attribute_transfer(audit,delivered["evidence"])
    assert restored["review"]==review
    result["reopen_verified"]=True
    (out/"report.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
