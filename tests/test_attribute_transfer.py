import csv
import io
import json
from copy import deepcopy
import unittest
from pyproj import Transformer
from shapely.geometry import Point,box,mapping
from generic_attribute_transfer import (audit_attribute_transfer,review_attribute_transfer,
    deliver_attribute_transfer,reopen_attribute_transfer)
from generic_point_review import _sha

CRS="EPSG:32631"
X,Y=500000,5000000
DECL={"meaning":"Observed class or value","spatial_object":"Individual mapped structure", "unit":"not applicable", "time":"2026 observed", "compatible":True}

def fc(*f):return {"type":"FeatureCollection","features":list(f)}
def feat(g,id=None,props=None):
    f={"type":"Feature","geometry":mapping(g) if g is not None else None,"properties":{} if props is None else props}
    if id is not None:f["id"]=id
    return f

def pt(x,y,id=None,props=None):return feat(Point(X+x,Y+y),id,props)
def poly(x,y,x2,y2,id=None,props=None):return feat(box(X+x,Y+y,X+x2,Y+y2),id,props)

def audit(p,g,**kwargs):
    config={"point_crs":CRS,"polygon_crs":CRS,"radius_m":0,"point_semantics":"observation","field":"v",
            "field_type":"numeric","declaration":DECL,"output_field":"transferred"}
    config.update(kwargs)
    return audit_attribute_transfer(p,g,**config)

def decision(a,i,action,point_key=None,reason="reviewed evidence"):
    return {"target_key":a["targets"][i]["target_key"],"action":action,"point_key":point_key,"reason":reason}

class TransferTests(unittest.TestCase):
    def test_unique_agreement_conflict_and_unresolved_native_output(self):
        p=fc(pt(1,1,"p0",{"v":0}),pt(31,1,"p1",{"v":7}),pt(32,2,"p2",{"v":7.0}),
             pt(61,1,"p3",{"v":8}),pt(62,2,"p4",{"v":9}))
        g=fc(poly(0,0,10,10,"A",{"name":"original"}),poly(30,0,40,10,"B",{"class":3}),
             poly(60,0,70,10,"C",{"keep":"yes"}),poly(90,0,100,10,"D",{"v":"old"}))
        orig=deepcopy(g);a=audit(p,g)
        self.assertEqual([t["status"] for t in a["targets"]],["proposal_unique","proposal_agreement","blocked_conflict","unresolved"])
        self.assertEqual(a["targets"][0]["proposal_value"],0)
        self.assertEqual(a["targets"][1]["proposal_point_keys"],["point-000002","point-000003"])
        ds=[decision(a,0,"accept_proposal"),decision(a,1,"accept_proposal"),decision(a,2,"unresolved"),decision(a,3,"unresolved")]
        r=review_attribute_transfer(a,ds,a["sha256"])
        with self.assertRaisesRegex(ValueError,"confirmation"):
            deliver_attribute_transfer(a,r,False)
        d=deliver_attribute_transfer(a,r,True)
        self.assertEqual(d["counts"]["accepted_unique"],1);self.assertEqual(d["counts"]["accepted_agreement"],1)
        self.assertEqual(d["counts"]["unresolved"],2)
        for i,(before,after) in enumerate(zip(orig["features"],d["geojson"]["features"])):
            self.assertEqual(after["geometry"],before["geometry"]);self.assertEqual(after["id"],before["id"])
            self.assertEqual({k:v for k,v in after["properties"].items() if k!="transferred"},before["properties"])
            self.assertEqual(after["properties"]["transferred"],[0,7,None,None][i])
        self.assertEqual(g,orig);self.assertEqual(d["geojson"]["crs"]["properties"]["name"],CRS)
        self.assertEqual(d["decision_sha256"],r["sha256"])
        reopened=reopen_attribute_transfer(a,json.loads(json.dumps(d["evidence"])))
        self.assertEqual(reopened["decision_sha256"],r["sha256"])
        self.assertEqual(reopened["geojson_sha256"],d["geojson_sha256"])

    def test_missing_invalid_duplicate_direct_blocks_nearby_override(self):
        p=fc(pt(1,1,"a",{"v":2}),pt(2,2,"same",{"v":2}),pt(3,3,"same",{"v":2}),
             pt(31,1,"b",{"v":3}),pt(31,1,"c",{"v":3}),pt(61,1,"d",{}),pt(62,2,"e",{"v":4}),
             pt(91,1,"f",{"v":"4"}),pt(92,2,"g",{"v":False}),pt(111,1,"near",{"v":8}))
        g=fc(poly(0,0,10,10,"A"),poly(30,0,40,10,"B"),poly(60,0,70,10,"C"),poly(90,0,110,10,"D"))
        a=audit(p,g,radius_m=5)
        self.assertEqual([t["status"] for t in a["targets"]],["blocked_direct"]*4)
        self.assertIn("duplicate_point_id",a["targets"][0]["reasons"])
        self.assertIn("duplicate_point_geometry",a["targets"][1]["reasons"])
        self.assertIn("missing",a["targets"][2]["reasons"])
        self.assertIn("invalid_type",a["targets"][3]["reasons"])
        self.assertEqual(a["targets"][3]["eligible_nearby_point_keys"],[])
        near=next(c for c in a["targets"][3]["candidates"] if c["point_key"]=="point-000010")
        self.assertIn("direct_evidence_exists",near["reasons"])

    def test_boundary_multiple_owner_and_owned_elsewhere_not_nearby(self):
        g=fc(poly(0,0,10,10,"A"),poly(8,0,18,10,"B"),poly(21,0,31,10,"C"))
        p=fc(pt(0,3,"boundary",{"v":1}),pt(9,3,"multi",{"v":2}),pt(17,4,"owned B",{"v":3}))
        a=audit(p,g,radius_m=8)
        self.assertEqual(a["targets"][0]["status"],"unresolved")
        self.assertEqual(a["targets"][1]["status"],"proposal_unique")
        self.assertEqual(a["targets"][2]["status"],"unresolved")
        self.assertEqual(a["targets"][2]["candidates"],[])
        self.assertTrue(all(not c["eligible_direct"] and not c["eligible_nearby"] for c in a["targets"][0]["candidates"]))
        self.assertEqual(a["targets"][1]["proposal_value"],3)

    def test_nearby_competition_requires_explicit_one_target(self):
        p=fc(pt(12,5,"near",{"v":4}))
        g=fc(poly(0,0,10,10,"A"),poly(14,0,24,10,"B"))
        a=audit(p,g,radius_m=5)
        self.assertEqual([t["status"] for t in a["targets"]],["nearby_review","nearby_review"])
        self.assertEqual(a["targets"][0]["eligible_nearby_point_keys"],["point-000001"])
        with self.assertRaisesRegex(ValueError,"already selected"):
            review_attribute_transfer(a,[decision(a,0,"select_nearby","point-000001"),decision(a,1,"select_nearby","point-000001")],a["sha256"])
        with self.assertRaisesRegex(ValueError,"nonempty"):
            review_attribute_transfer(a,[decision(a,0,"select_nearby","point-000001",reason=""),decision(a,1,"unresolved")],a["sha256"])
        r=review_attribute_transfer(a,[decision(a,0,"select_nearby","point-000001"),decision(a,1,"unresolved")],a["sha256"])
        d=deliver_attribute_transfer(a,r,True)
        self.assertEqual(d["counts"]["selected_nearby"],1)
        self.assertEqual([f["properties"]["transferred"] for f in d["geojson"]["features"]],[4,None])

    def test_strict_types_categories_booleans_and_no_normalization(self):
        g=fc(poly(0,0,10,10,"T"))
        a=audit(fc(pt(1,1,props={"v":"A"}),pt(2,2,props={"v":"A "})),g,field_type="category")
        self.assertEqual(a["targets"][0]["status"],"blocked_conflict")
        a=audit(fc(pt(1,1,props={"v":True}),pt(2,2,props={"v":1})),g,field_type="boolean")
        self.assertEqual(a["targets"][0]["status"],"blocked_direct")
        a=audit(fc(pt(1,1,props={"v":False})),g,field_type="boolean")
        self.assertIs(a["targets"][0]["proposal_value"],False)
        a=audit(fc(pt(1,1,props={"v":" "})),g,field_type="text")
        self.assertEqual(a["targets"][0]["status"],"blocked_direct")

    def test_identity_conflict_missing_duplicate_and_strict_type(self):
        g=fc(poly(0,0,10,10,"A",{"idv":10}),poly(30,0,40,10,"B",{"idv":20}),
             poly(60,0,70,10,"C",{"idv":30}),poly(90,0,100,10,"D",{}),
             poly(120,0,130,10,"E",{"idv":50}),poly(150,0,160,10,"F",{"idv":50}))
        p=fc(pt(1,1,"a",{"v":1900,"pid":10}),pt(2,2,"b",{"v":1900,"pid":11}),
             pt(31,1,"c",{"v":2000,"pid":"20"}),pt(61,1,"d",{"v":2000,"pid":30}),
             pt(62,2,"e",{"v":2000,"pid":30}),pt(91,1,"f",{"v":2000,"pid":40}),pt(121,1,"g",{"v":2001,"pid":50}))
        a=audit(p,g,source_identity_field="pid",target_identity_field="idv")
        self.assertEqual([t["status"] for t in a["targets"]],["blocked_direct","blocked_direct","blocked_direct","blocked_target","blocked_target","blocked_target"])
        self.assertIn("identity_conflict",a["targets"][0]["reasons"])
        self.assertEqual(a["targets"][1]["candidates"][0]["identity_status"],"identity_conflict")
        self.assertIn("duplicate_source_identity",a["targets"][2]["reasons"])
        self.assertIn("missing_target_identity",a["targets"][3]["reasons"])
        self.assertEqual(a["counts"]["source_identity_duplicate_rows"],2)
        self.assertEqual(a["counts"]["target_identity_duplicate_rows"],2)
        without=audit(p,g)
        self.assertEqual(without["targets"][0]["status"],"proposal_agreement")
        self.assertFalse(without["metadata"]["identity_guard"])
        match=audit(fc(pt(1,1,props={"v":7,"pid":10})),fc(g["features"][0]),source_identity_field="pid",target_identity_field="idv")
        self.assertEqual(match["targets"][0]["status"],"proposal_unique")
        with self.assertRaisesRegex(ValueError,"both"):
            audit(p,g,source_identity_field="pid")

    def test_empty_invalid_geometry_and_duplicate_target_diagnostics(self):
        p=fc(feat(None,"bad",{"v":3}),pt(2,2,"valid",{"v":4}))
        g=fc(poly(0,0,10,10,"T"),feat(None,"bad target"))
        a=audit(p,g)
        self.assertEqual(a["counts"]["points_invalid"],1)
        self.assertEqual(a["targets"][1]["status"],"blocked_target")
        r=review_attribute_transfer(a,[decision(a,0,"accept_proposal"),decision(a,1,"unresolved")],a["sha256"])
        with self.assertRaisesRegex(ValueError,"invalid geometry"):
            deliver_attribute_transfer(a,r,True)
        a=audit(fc(),fc(poly(0,0,10,10,"A"),poly(20,0,30,10,"A")))
        self.assertTrue(all(t["status"]=="blocked_target" for t in a["targets"]))
        a=audit(fc(),fc(poly(0,0,10,10,"A")))
        self.assertEqual(a["targets"][0]["status"],"unresolved")

    def test_mixed_crs_native_geometry_and_configuration_validation(self):
        t=Transformer.from_crs(CRS,"EPSG:4326",always_xy=True)
        p=fc(feat(Point(*t.transform(X+3,Y+3)),"p",{"v":5}))
        g=fc(poly(0,0,10,10,"T",{"Existing":1}))
        a=audit(p,g,point_crs=None)
        self.assertEqual(a["targets"][0]["status"],"proposal_unique")
        for output in ("existing","GEOMETRY","id","crs","properties"):
            with self.assertRaises(ValueError):audit(p,g,point_crs=None,output_field=output)
        for mode in ("grid_centroid",None):
            with self.assertRaisesRegex(ValueError,"grid centroids"):
                audit(p,g,point_crs=None,point_semantics=mode)
        with self.assertRaisesRegex(ValueError,"declaration"):
            audit(p,g,point_crs=None,declaration={"meaning":"x"})

    def test_decision_binding_tampering_csv_closure_and_reopen(self):
        p=fc(pt(1,1,"=point",{"v":"=raw"}),pt(2,2,"second",{"v":"=raw"}))
        g=fc(poly(0,0,10,10,"@target"),poly(20,0,30,10,"empty"))
        a=audit(p,g,field_type="text")
        ds=[decision(a,0,"accept_proposal"),decision(a,1,"unresolved",reason="=reason")]
        with self.assertRaisesRegex(ValueError,"stale"):
            review_attribute_transfer(a,ds,"wrong-sha")
        with self.assertRaisesRegex(ValueError,"Exactly one"):
            review_attribute_transfer(a,ds[:1],a["sha256"])
        with self.assertRaisesRegex(ValueError,"No eligible"):
            review_attribute_transfer(a,[ds[0],decision(a,1,"accept_proposal")],a["sha256"])
        with self.assertRaisesRegex(ValueError,"nonempty"):
            review_attribute_transfer(a,[ds[0],decision(a,1,"unresolved",reason="")],a["sha256"])
        r=review_attribute_transfer(a,ds,a["sha256"]);d=deliver_attribute_transfer(a,r,True)
        rows=list(csv.DictReader(io.StringIO(d["csv"])))
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]["target_source_id"],"'@target")
        self.assertEqual(rows[0]["point_source_id"],"'=point")
        self.assertEqual(rows[0]["raw_value_json"],'"=raw"')
        self.assertEqual(rows[-1]["reason"],"'=reason")
        self.assertEqual({r["target_key"] for r in rows},{t["target_key"] for t in a["targets"]})
        bad=deepcopy(a);bad["targets"][0]["proposal_value"]="forged";bad["sha256"]=_sha({k:v for k,v in bad.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"reproduced"):
            review_attribute_transfer(bad,ds,bad["sha256"])
        badr=deepcopy(r);badr["decisions"][0]["assigned_value"]="forged";badr["sha256"]=_sha({k:v for k,v in badr.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"reproduced"):
            deliver_attribute_transfer(a,badr,True)
        changed=audit(p,g,field_type="text",output_field="other")
        with self.assertRaisesRegex(ValueError,"does not match"):
            reopen_attribute_transfer(changed,d["evidence"])
        bade=deepcopy(d["evidence"]);bade["geojson_sha256"]="forged";bade["sha256"]=_sha({k:v for k,v in bade.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"fingerprint"):
            reopen_attribute_transfer(a,bade)

if __name__=="__main__":unittest.main()
