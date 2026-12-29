import csv
import io
import json
import unittest
from copy import deepcopy
from generic_area_allocation import allocate_area
from generic_grid_allocation_workflow import run_workflow
from generic_observation_validation import validate,reopen_validation
from test_area_allocation import fc,poly,CRS
from test_grid_allocation_workflow import inputs

def cfg(**kw):
    return {"id_kind":"feature_id","target_id_field":None,"observation_id_column":"id","observation_value_column":"observed",
            "estimate_unit":"people","observation_unit":"people","estimate_date":"2020","observation_date":"2020",
            "observation_reference":"Synthetic held-out observations","relationship":"same_source","minimum_coverage":1,
            "variant":"uniform","confirmed":True,**kw}

def area_request():
    s=fc(poly(0,0,100,100,"S1",{"total":100}),poly(200,0,300,100,"S2",{"total":0}))
    t=fc(poly(0,0,50,100,"A",{"gid":"0001"}),poly(50,0,150,100,"B",{"gid":"0002"}),
         poly(200,0,300,100,"C",{"gid":"0003"}),poly(400,0,500,100,"D",{"gid":"0004"}))
    p={"source_collection":s,"target_collection":t,"source_crs":CRS,"target_crs":CRS,"field":"total","semantics":"additive_total"}
    return {"mode":"area","payload":p,"expected_sha":allocate_area(**p)["sha256"],"observation_raw":"id,observed\nA,40\nB,30\nC,0\nD,8\nX,9\n","config":cfg(minimum_coverage=.9999)}

class ObservationValidationTests(unittest.TestCase):
    def test_metrics_and_uncovered_null(self):
        r=area_request();out=validate(**r);a=out["result"];m=a["metrics"];rows={x["stable_id"]:x for x in a["rows"]}
        self.assertEqual(m["scored"],2);self.assertEqual(m["zero_observation_count"],1);self.assertEqual(m["relative_count"],1)
        self.assertAlmostEqual(m["mae"],5,delta=.005);self.assertAlmostEqual(m["rmse"],10/2**.5,delta=.005)
        self.assertAlmostEqual(m["bias"],5,delta=.005);self.assertAlmostEqual(m["mean_absolute_relative_error"],.25,delta=.0001)
        self.assertEqual(rows["B"]["status"],"below_coverage");self.assertIsNone(rows["D"]["estimate"])
        self.assertEqual(rows["D"]["observed"],8);self.assertEqual(rows["C"]["estimate"],0)
        self.assertIsNone(rows["C"]["relative_absolute_error"]);self.assertEqual(a["counts"]["unmatched_observation"],1)
        geo=json.loads(out["geojson"]);self.assertIsNone(geo["features"][3]["properties"]["estimate"])
        c=list(csv.DictReader(io.StringIO(out["csv"])));self.assertEqual(c[3]["estimate"],"");self.assertEqual(c[4]["status"],"unmatched_observation_id")
        self.assertEqual(reopen_validation(r,out["evidence_json"]),out)
    def test_default_full_coverage_does_not_ignore_projection_gap(self):
        r=area_request();r["config"]["minimum_coverage"]=1
        rows={x["stable_id"]:x for x in validate(**r)["result"]["rows"]}
        self.assertEqual(rows["A"]["status"],"below_coverage");self.assertGreater(rows["A"]["coverage_fraction"],.9999)

    def test_partial_threshold_and_missing(self):
        r=area_request();r["observation_raw"]="id,observed\nA,\nB,30\nD,8\n";r["config"]["minimum_coverage"]=.4
        m=validate(**r)["result"];self.assertEqual(m["metrics"]["scored"],1)
        self.assertEqual(m["counts"]["missing_observation"],2);self.assertEqual(m["counts"]["no_source_support"],1)
    def test_zero_scored(self):
        r=area_request();r["observation_raw"]="id,observed\nX,9\n"
        m=validate(**r)["result"];self.assertIsNone(m["metrics"]["mae"]);self.assertEqual(m["metrics"]["scored"],0)
    def test_property_id_preserves_leading_zero_and_duplicate_block(self):
        r=area_request();r["config"].update(id_kind="property",target_id_field="gid");r["observation_raw"]="id,observed\n0001,40\n1,9\n"
        a=validate(**r)["result"];self.assertEqual(a["rows"][0]["stable_id"],"0001");self.assertEqual(a["counts"]["unmatched_observation"],1)
        r["payload"]["target_collection"]["features"][1]["properties"]["gid"]="0001";r["expected_sha"]=allocate_area(**r["payload"])["sha256"]
        with self.assertRaisesRegex(ValueError,"Duplicate target ID"):validate(**r)
    def test_duplicate_bad_csv_units_date(self):
        for raw in ("id,observed\nA,1\nA,2\n","id,id\nA,2\n","id,observed\nA,NaN\n","id,observed\nA,-1\n","id,observed\nA,1,2\n"):
            r=area_request();r["observation_raw"]=raw
            with self.assertRaises(ValueError):validate(**r)
        for k,v in (("observation_unit","kg"),("observation_date","2021"),("confirmed",False),("minimum_coverage",0),("target_id_field","bad")):
            r=area_request();r["config"][k]=v
            with self.assertRaises(ValueError):validate(**r)
    def test_wrong_allocation_or_observation_evidence_refused(self):
        r=area_request();out=validate(**r);r["expected_sha"]="0"*64
        with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):validate(**r)
        r=area_request();r["observation_raw"]+="\n"
        with self.assertRaises(ValueError):reopen_validation(r,out["evidence_json"])
        r=area_request();r["config"]["minimum_coverage"]=.9
        with self.assertRaisesRegex(ValueError,"differs"):reopen_validation(r,out["evidence_json"])
        old=json.loads(out["evidence_json"]);old["metrics"]["mae"]=0
        with self.assertRaisesRegex(ValueError,"seal mismatch"):reopen_validation(area_request(),json.dumps(old))
    def test_grid_current_recomputed_and_declared_unit(self):
        p=inputs();e=run_workflow(**p)["result"]
        r={"mode":"grid","payload":p,"expected_sha":e["sha256"],"observation_raw":"id,observed\nT1,40\n","config":cfg()}
        out=validate(**r);self.assertAlmostEqual(out["result"]["metrics"]["mae"],5,places=5)
        self.assertEqual(reopen_validation(r,out["evidence_json"]),out)
        r["config"].update(estimate_unit="kg",observation_unit="kg")
        with self.assertRaisesRegex(ValueError,"checked grid allocation"):validate(**r)
    def test_auxiliary_selected_estimator(self):
        p=inputs(single=True);target=json.loads(p["target_raw"]);target["features"][0]["id"]="aux";target["features"][0]["properties"]={}
        p["ancillary_raw"]=json.dumps(target);p["allocation_config"].update(method="auxiliary",ancillary={"crs":"EPSG:3035","weight_mode":"mask","weight_field":None,"weight_unit":"1","coverage_mode":"documented_outside_zero","metadata_reference":"Synthetic complete mask"})
        r={"mode":"grid","payload":p,"expected_sha":run_workflow(**p)["result"]["sha256"],"observation_raw":"id,observed\nT1,90\n","config":cfg(variant="auxiliary",minimum_coverage=.9999)}
        self.assertAlmostEqual(validate(**r)["result"]["metrics"]["mae"],10,places=4)
        r["config"]["variant"]="uniform";self.assertAlmostEqual(validate(**r)["result"]["metrics"]["mae"],40,places=4)

if __name__=="__main__":unittest.main()
