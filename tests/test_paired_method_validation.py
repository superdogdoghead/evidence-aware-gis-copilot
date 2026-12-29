import csv,io,json,unittest
from copy import deepcopy
from generic_ancillary_area import compare_ancillary
from generic_grid_allocation_workflow import run_workflow
from generic_observation_validation import validate,reopen_validation
from generic_paired_method_validation import _pair_rows
from test_ancillary_area import inputs,payload,feature,box
from test_grid_allocation_workflow import inputs as grid_inputs
from test_observation_validation import cfg

def request():
    args=inputs();args[1]["features"].append(feature("T3",box(4)))
    p=payload(args)
    return {"mode":"weighted","payload":p,"expected_sha":compare_ancillary(**p)["sha256"],"observation_raw":"id,observed\nT1,0\nT2,50\nT3,12\nX,1\n","config":cfg(variant="both",minimum_coverage=.9999)}

class PairedValidationTests(unittest.TestCase):
 def test_equal_sample_metrics_zero_and_uncovered(self):
    r=request();out=validate(**r);v=out["result"];u=v["metrics"]["uniform"];a=v["metrics"]["auxiliary"]
    self.assertEqual(u["scored"],2);self.assertEqual(a["scored"],2);self.assertEqual(u["relative_count"],1);self.assertEqual(a["relative_count"],1);self.assertEqual(u["zero_observation_count"],1)
    self.assertAlmostEqual(u["mae"],25,places=4);self.assertAlmostEqual(a["mae"],10,places=4)
    self.assertAlmostEqual(u["bias"],15,places=4);self.assertAlmostEqual(a["bias"],5,places=4)
    self.assertAlmostEqual(u["mean_absolute_relative_error"],.2,places=4);self.assertAlmostEqual(a["mean_absolute_relative_error"],.1,places=4)
    self.assertEqual(len(v["pair_sample"]),2);self.assertEqual(v["counts"]["no_source_support"],1);self.assertEqual(v["counts"]["unmatched_observation"],1)
    self.assertEqual(v["rows"][2]["models"]["uniform"]["estimate"],None);self.assertEqual(v["rows"][2]["models"]["auxiliary"]["estimate"],None)
    self.assertAlmostEqual(v["balance"]["uniform"]["allocated"]+v["balance"]["uniform"]["residual"],120,places=5)
    self.assertAlmostEqual(v["balance"]["auxiliary"]["allocated"]+v["balance"]["auxiliary"]["residual"],120,places=5)
    self.assertEqual(reopen_validation(r,out["evidence_json"]),out)
    g=json.loads(out["geojson"]);self.assertIsNone(g["features"][2]["properties"]["uniform_estimate"]);self.assertIsNone(g["features"][2]["properties"]["auxiliary_estimate"])
    s=list(csv.DictReader(io.StringIO(out["csv"])));self.assertEqual(s[2]["uniform_estimate"],"")
 def test_model_specific_missing_never_changes_pair_sample(self):
    r=request();base=compare_ancillary(**r["payload"]);targets=deepcopy(base["targets"])
    targets[0]["ancillary_estimate"]=None # adversarial result-representation counterexample
    rows,_=_pair_rows(targets,{"T1":0,"T2":50},r["config"],True)
    self.assertEqual(rows[0]["status"],"model_missing");self.assertEqual(rows[0]["models"]["uniform"]["status"],"eligible");self.assertEqual(rows[0]["models"]["auxiliary"]["status"],"model_missing")
    self.assertIsNone(rows[0]["models"]["uniform"]["absolute_error"]);self.assertEqual(rows[1]["status"],"scored")
 def test_no_observations_never_claims_error(self):
    r=request();r["observation_raw"]=None
    r["config"].update(relationship="not_provided",observation_id_column="",observation_value_column="",observation_unit="",observation_date="",observation_reference="")
    out=validate(**r);v=out["result"];self.assertFalse(v["has_observations"]);self.assertIsNone(v["observation_raw_sha256"]);self.assertEqual(v["counts"]["numeric_only"],2)
    for k in ("uniform","auxiliary"):self.assertIsNone(v["metrics"][k]["mae"]);self.assertEqual(v["metrics"][k]["scored"],0)
    self.assertAlmostEqual(v["rows"][0]["difference"],-25,places=4)
    self.assertEqual(reopen_validation(r,out["evidence_json"]),out)
 def test_mismatch_and_changed_data_or_settings(self):
    r=request();out=validate(**r);r["expected_sha"]="0"*64
    with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):validate(**r)
    r=request();r["payload"]["ancillary_raw"]+=" "
    with self.assertRaisesRegex(ValueError,"fingerprint mismatch"):validate(**r)
    r=request();r["config"]["minimum_coverage"]=.9
    with self.assertRaisesRegex(ValueError,"differs"):reopen_validation(r,out["evidence_json"])
    r=request();r["config"]["observation_unit"]="kWh"
    with self.assertRaisesRegex(ValueError,"Unit mismatch"):validate(**r)
    r=request();r["observation_raw"]="id,observed\nT1,1\nT1,2\n"
    with self.assertRaisesRegex(ValueError,"Duplicate"):validate(**r)
 def test_grid_auxiliary_direct_pair(self):
    p=grid_inputs(single=True);target=json.loads(p["target_raw"]);target["features"][0]["id"]="aux";target["features"][0]["properties"]={}
    p["ancillary_raw"]=json.dumps(target);p["allocation_config"].update(method="auxiliary",ancillary={"crs":"EPSG:3035","weight_mode":"mask","weight_field":None,"weight_unit":"1","coverage_mode":"documented_outside_zero","metadata_reference":"Synthetic mask"})
    r={"mode":"grid","payload":p,"expected_sha":run_workflow(**p)["result"]["sha256"],"observation_raw":"id,observed\nT1,90\n","config":cfg(variant="both",minimum_coverage=.9999)}
    v=validate(**r)["result"];self.assertAlmostEqual(v["metrics"]["uniform"]["mae"],40,places=4);self.assertAlmostEqual(v["metrics"]["auxiliary"]["mae"],10,places=4)
    self.assertEqual(v["metrics"]["uniform"]["scored"],v["metrics"]["auxiliary"]["scored"])
 def test_standalone_single_model_still_works(self):
    r=request();r["config"]["variant"]="auxiliary";v=validate(**r)["result"];self.assertAlmostEqual(v["metrics"]["mae"],10,places=4)

if __name__=="__main__":unittest.main()
