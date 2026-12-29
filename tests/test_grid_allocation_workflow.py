import hashlib
import csv
import io
import json
import unittest
from generic_grid_support import reconstruct_grid
from generic_grid_allocation_workflow import grid_binding,run_workflow,reopen_workflow
from generic_point_review import _sha

def inputs(single=False):
    points=[[4321050,3210050],[4321150,3210050],[4321050,3210150],[4321250,3210150]]
    values=[45,20,0,85]
    if single:points=points[:1];values=[100]
    grid={"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3035"}},
          "features":[{"type":"Feature","id":f"S{i+1}","properties":{"people":v},"geometry":{"type":"Point","coordinates":xy}}
                      for i,(xy,v) in enumerate(zip(points,values))]}
    raw=json.dumps(grid,indent=2)
    config={"crs":"EPSG:3035","size_m":"100","position":"center","origin_x":"0","origin_y":"0",
            "metadata_reference":"Synthetic 100 m square lattice; documented centre XY","confirmed":True}
    built=reconstruct_grid(raw,config)
    support=json.loads(built["support_json"])
    target={**support,"features":[support["features"][0]]}
    target["features"][0]["id"]="T1"
    if single:
        x,y=4321000,3210000
        target["features"][0]["geometry"]["coordinates"]=[[[x,y],[x+50,y],[x+50,y+100],[x,y+100],[x,y]]]
    settings={"method":"uniform","field":"people","semantics":"additive_total","unit":"people",
              "target_crs":"EPSG:3035","confirmed":True,"ancillary":None}
    return {"grid_raw":raw,"grid_config":config,"checked_binding":grid_binding(built),
            "target_raw":json.dumps(target),"allocation_config":settings,"ancillary_raw":None}

def digest(text):return hashlib.sha256(text.encode("utf8")).hexdigest()

class GridAllocationWorkflowTests(unittest.TestCase):
    def test_uniform_exact_bound_handoff_and_output_hashes(self):
        p=inputs();out=run_workflow(**p);r=out["result"];a=r["downstream_result"]
        self.assertAlmostEqual(a["totals"]["allocated_total"],45,places=7)
        self.assertAlmostEqual(a["totals"]["residual_total"],105,places=7)
        self.assertEqual(a["metadata"]["source_sha256"],r["grid_binding"]["support_canonical_sha256"])
        self.assertEqual(r["source_support_raw_sha256"],r["grid_binding"]["support_canonical_sha256"])
        self.assertEqual(r["artifact_sha256"]["support_geojson"],digest(out["support_json"]))
        self.assertEqual(r["artifact_sha256"]["target_geojson"],digest(out["target_geojson"]))
        self.assertEqual(r["artifact_sha256"]["allocation_csv"],digest(out["csv"]))
        self.assertEqual(r["sha256"],_sha({k:v for k,v in r.items() if k!="sha256"}))

    def test_auxiliary_exact_bound_handoff_and_full_denominator(self):
        p=inputs(single=True);target=json.loads(p["target_raw"])
        target["features"][0]["properties"]={}
        target["features"][0]["id"]="A1"
        p["ancillary_raw"]=json.dumps(target)
        p["allocation_config"].update(method="auxiliary",ancillary={"crs":"EPSG:3035","weight_mode":"mask","weight_field":None,
                                  "weight_unit":"1","coverage_mode":"documented_outside_zero","metadata_reference":"Synthetic support mask; outside is explicitly zero"})
        r=run_workflow(**p)["result"];a=r["downstream_result"]
        self.assertAlmostEqual(a["totals"]["uniform_allocated"],50,places=4)
        self.assertAlmostEqual(a["totals"]["ancillary_allocated"],100,places=4)
        self.assertAlmostEqual(a["totals"]["ancillary_residual"],0,places=4)
        self.assertEqual(a["metadata"]["source_raw_sha256"],r["source_support_raw_sha256"])
        self.assertEqual(a["metadata"]["ancillary_raw_sha256"],r["ancillary_raw_sha256"])

    def test_stale_grid_raw_setting_or_forged_support_hash_refused(self):
        p=inputs()
        with self.assertRaisesRegex(ValueError,"binding does not match"):run_workflow(**{**p,"grid_raw":p["grid_raw"]+" "})
        with self.assertRaisesRegex(ValueError,"binding does not match"):run_workflow(**{**p,"grid_config":{**p["grid_config"],"metadata_reference":"changed"}})
        for key in p["checked_binding"]:
            with self.assertRaisesRegex(ValueError,"binding does not match"):
                run_workflow(**{**p,"checked_binding":{**p["checked_binding"],key:"0"*64}})

    def test_strict_additive_confirmation_and_no_hidden_auxiliary(self):
        p=inputs()
        for key,val in (("confirmed",False),("semantics","rate"),("unit",""),("field","missing")):
            with self.assertRaises(ValueError):run_workflow(**{**p,"allocation_config":{**p["allocation_config"],key:val}})
        with self.assertRaisesRegex(ValueError,"does not accept ancillary"):run_workflow(**{**p,"ancillary_raw":p["target_raw"]})

    def test_reopen_requires_original_target_grid_settings_and_outputs(self):
        p=inputs();out=run_workflow(**p)
        self.assertEqual(reopen_workflow(p,out["evidence_json"]),out)
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_workflow({**p,"target_raw":p["target_raw"]+" "},out["evidence_json"])
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_workflow({**p,"allocation_config":{**p["allocation_config"],"unit":"persons"}},out["evidence_json"])
        altered=out["result"];altered["artifact_sha256"]["target_geojson"]="0"*64
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):reopen_workflow(p,json.dumps(altered))

    def test_uniform_outside_target_null_in_geojson(self):
        p=inputs();target=json.loads(p["target_raw"])
        target["features"].append({"type":"Feature","id":"outside","properties":{},
            "geometry":{"type":"Polygon","coordinates":[[[4321500,3210000],[4321600,3210000],[4321600,3210100],[4321500,3210100],[4321500,3210000]]]}})
        p["target_raw"]=json.dumps(target)
        out=run_workflow(**p);geo=json.loads(out["target_geojson"])
        self.assertIsNone(geo["features"][1]["properties"]["uniform_estimate"])
        self.assertEqual(geo["features"][1]["properties"]["status"],"outside_source_support")
        rows=list(csv.DictReader(io.StringIO(out["csv"])))
        row=next(r for r in rows if r["target_support_status"]=="outside_source_support")
        self.assertEqual(row["target_allocated"],"")
        self.assertEqual(row["target_coverage_fraction"],"0.0")
