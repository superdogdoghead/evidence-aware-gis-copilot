import base64,copy,json,tempfile,unittest
from pathlib import Path
from shapely.geometry import box,mapping
from generic_snapshot import snapshot,project
from generic_version_review import evaluate,comparison
from generic_foundation import digest
import engine

FIELDS={"primary":"rid","comparison":"rid"}
CFG={"mapping":{"mode":"generic_spatial","version":"mapping/2","mappings":[]},"scopes":{"primary":{"mode":"all"},"comparison":{"mode":"all"}},"rule":{"min_area_m2":4,"iou":.5,"larger_fraction":.65,"smaller_fraction":.1}}
def feature(rid,x,y,w=10,h=10,**attrs):
 return {"type":"Feature","properties":{"rid":rid,**attrs},"geometry":mapping(box(500000+x,5500000+y,500000+x+w,5500000+y+h))}
def bundle(folder,fs,name):
 p=Path(folder)/name;p.write_text(json.dumps({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:32632"}},"features":fs}))
 return engine.load_layer(p,p.name,"Features"),p
def setup(folder):
 # Shared anchors freeze the analysis CRS. Only interior records change.
 a=[feature("min",0,0),feature("A",40,30),feature("B",80,30),feature("D",120,30),feature("M",160,30),feature("max",250,100)]
 b=[feature("min",0,0),feature("A",40,30),feature("B",80,30),feature("D",120,30),feature("M",160,30),feature("max",250,100)]
 aa=copy.deepcopy(a);bb=copy.deepcopy(b)
 # A barely shifts but still forms one-to-one; B unchanged; D disappears;
 # N new; M splits into two comparison records (ambiguous stable membership).
 aa[1]["geometry"]=feature("A",41,30)["geometry"];aa.pop(3);bb.pop(3)
 aa.append(feature("N",200,50));bb.append(feature("N",200,50))
 bb[-3]["geometry"]=feature("M",160,30,6)["geometry"];bb.append(feature("M2",166,30,4))
 oa,pa=bundle(folder,a,"old-a.geojson");ob,pb=bundle(folder,b,"old-b.geojson")
 na,_=bundle(folder,list(reversed(aa)),"new-a.geojson");nb,_=bundle(folder,list(reversed(bb)),"new-b.geojson")
 old={"alkis":oa,"osm":ob};new={"alkis":na,"osm":nb}
 s=snapshot(old,CFG,"Version QA")
 target=next(c["id"] for c in s["result"]["cases"] if oa[0]["features"][1]["key"] in c["members"]["alkis"])
 p=project(s,{target:{"case":target,"snapshot":s["sha256"],"state":"Review completed","note":"previous only"}},target)
 current=snapshot(new,CFG,"Version QA")
 return old,new,p,current,pa,pb

class VersionTests(unittest.TestCase):
 def test_exact_diff_scope_identity_notes(self):
  with tempfile.TemporaryDirectory() as d:
   old,new,p,current,a,b=setup(d)
   r=comparison(p,old,current,new,FIELDS,True)
   self.assertEqual(r["current_counts"],{"new":1,"changed":1,"unchanged":3,"incomparable":1})
   self.assertEqual(r["previous_only_counts"],{"disappeared":1,"incomparable":0})
   changed=next(x for x in r["rows"] if x["status"]=="changed")
   self.assertEqual(changed["previous_reviews"][0]["note"],"previous only")
   self.assertIn("geometry",changed["reason"])
   self.assertEqual(r["sha256"],digest({k:v for k,v in r.items() if k!="sha256"}))
   payload={"snapshot":current["sha256"],"previous_project":json.dumps(p),"previous_sources":{"alkis":base64.b64encode(a.read_bytes()).decode(),"osm":base64.b64encode(b.read_bytes()).decode()},"stable_id_fields":FIELDS,"same_coverage":True,"expected_report":json.dumps(r)}
   self.assertEqual(evaluate(current,new,payload),r)
   payload["expected_report"]=json.dumps({**r,"sha256":"0"*64})
   with self.assertRaisesRegex(ValueError,"Saved version report differs"):evaluate(current,new,payload)
   payload["expected_report"]=json.dumps(r)
   payload["previous_sources"]["alkis"]=base64.b64encode(a.read_bytes()+b" ").decode()
   with self.assertRaisesRegex(ValueError,"Previous source mismatch"):evaluate(current,new,payload)
 def test_gates(self):
  with tempfile.TemporaryDirectory() as d:
   old,new,p,current,*_=setup(d)
   with self.assertRaisesRegex(ValueError,"Declare"):comparison(p,old,current,new,FIELDS,False)
   with self.assertRaisesRegex(ValueError,"Incompatible"):comparison(p,old,snapshot(new,{**CFG,"rule":{**CFG["rule"],"iou":.8}},"Version QA"),new,FIELDS,True)
   with self.assertRaisesRegex(ValueError,"absent"):comparison(p,old,current,new,{**FIELDS,"primary":"invented"},True)
   bad=copy.deepcopy(new);bad["alkis"][0]["features"][1]["attributes"]["rid"]=bad["alkis"][0]["features"][0]["attributes"]["rid"]
   with self.assertRaisesRegex(ValueError,"Duplicate"):comparison(p,old,current,bad,FIELDS,True)
   bad=copy.deepcopy(new);del bad["alkis"][0]["features"][0]["attributes"]["rid"]
   with self.assertRaisesRegex(ValueError,"Missing or invalid"):comparison(p,old,current,bad,FIELDS,True)
 def test_exact_mapped_facts_no_binding_false_positive(self):
  from generic_example import example
  from generic_foundation import field_ref,revision
  with tempfile.TemporaryDirectory() as d:
   a=[feature("A",0,0,height_m=10),feature("B",50,50,height_m=20)]
   b=copy.deepcopy(a);c=copy.deepcopy(a);c[0]["properties"]["height_m"]=14
   oa,_=bundle(d,a,"a.geojson");ob,_=bundle(d,b,"b.geojson");na,_=bundle(d,c,"a2.geojson");nb,_=bundle(d,list(reversed(b)),"b2.geojson")
   old={"alkis":oa,"osm":ob};new={"alkis":na,"osm":nb}
   _,template=example(10,10,("m","m"),tolerance=dict(value=1,unit="m"))
   def cfg(bundles):
    cfg=copy.deepcopy(template);r=cfg["mapping"]["mappings"][0]
    for role,slot in (("primary","alkis"),("comparison","osm")):r[role]=field_ref(role,bundles[slot][0],"height_m")
    r["revision"]=revision(r);return cfg
   s=snapshot(old,cfg(old),"Version mapped QA");t=snapshot(new,cfg(new),"Version mapped QA")
   p=project(s,{},s["result"]["cases"][0]["id"])
   report=comparison(p,old,t,new,FIELDS,True)
   self.assertEqual(report["current_counts"],{"new":0,"changed":1,"unchanged":1,"incomparable":0})
   changed=next(r for r in report["rows"] if r["status"]=="changed")
   self.assertEqual(set(changed["reason"]),{"mapped_attributes","attribute_evidence"})
   # Different units/method/rule: refuse even if record identities overlap.
   incompatible=cfg(new);row=incompatible["mapping"]["mappings"][0];row["tolerance"]["value"]=2;row["revision"]=revision(row)
   with self.assertRaisesRegex(ValueError,"Incompatible"):comparison(p,old,snapshot(new,incompatible,"Version mapped QA"),new,FIELDS,True)
 def test_same_fixed_aoi_enter_exit_not_disappearance(self):
  from generic_aoi import parse_aoi_geojson
  with tempfile.TemporaryDirectory() as d:
   pts=[feature("min",0,0),feature("leave",40,40),feature("enter",90,40),feature("max",250,100)]
   a=copy.deepcopy(pts);b=copy.deepcopy(pts);aa=copy.deepcopy(a);bb=copy.deepcopy(b)
   for fs in (aa,bb):
    fs[1]["geometry"]=feature("leave",90,50)["geometry"];fs[2]["geometry"]=feature("enter",40,50)["geometry"]
   oa,_=bundle(d,a,"a.geojson");ob,_=bundle(d,b,"b.geojson");na,_=bundle(d,aa,"a2.geojson");nb,_=bundle(d,bb,"b2.geojson")
   old={"alkis":oa,"osm":ob};new={"alkis":na,"osm":nb}
   aoi=parse_aoi_geojson(json.dumps({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:32632"}},"features":[{"type":"Feature","properties":{},"geometry":mapping(box(500030,5500030,500065,5500065))}]}).encode(),"same.geojson")
   conf={**CFG,"aoi":aoi};s=snapshot(old,conf,"Same AOI");t=snapshot(new,conf,"Same AOI")
   p=project(s,{},s["result"]["cases"][0]["id"]);r=comparison(p,old,t,new,FIELDS,True)
   self.assertEqual(r["current_counts"],{"new":0,"changed":0,"unchanged":0,"incomparable":1})
   self.assertEqual(r["previous_only_counts"],{"disappeared":0,"incomparable":1})
   self.assertEqual({x["reason"][0] for x in r["rows"]},{"entered_scope","left_scope"})
