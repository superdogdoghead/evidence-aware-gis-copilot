import copy
import csv
import io
import json
import math
import unittest
from generic_scenario_comparison import comparison, reopen

RAW="id,base,alternative,blend\n001,10,12,11\n002,0,2,1\n003,20,,20\n004,5,8,6\n005,,7,6\n006,3,3,3\n"
REF="ref_id,observed\n001,13\n002,0\n003,22\n004,\n005,10\n999,99\n"
def args(ref=True):
    c={"id_column":"id","columns":["base","alternative","blend"],"baseline":"base","quantity":"count","unit":"items","period":"2022","support":"declared stable cells","semantics":"additive_total","source":"synthetic scenario definitions","confirmed":True,"reference":None}
    if ref: c["reference"]={**{k:c[k] for k in ("quantity","unit","period","support","semantics")},"id_column":"ref_id","value_column":"observed","source":"synthetic reference, purposive sample","relationship":"same_source","confirmed":True}
    return {"raw":RAW,"config":c,"reference_raw":REF if ref else None}

class ScenarioTests(unittest.TestCase):
    def test_equal_common_sample_and_zero_denominator(self):
        r=comparison(**args())["result"]; s=r["sample"];m=r["models"]
        self.assertEqual((s["roster_n"],s["common_n"],s["reference_scored_n"]),(6,4,2))
        self.assertEqual(s["reference_outside_roster_ids"],["999"])
        self.assertEqual(s["status_counts"],{"scored":2,"incomplete_scenarios":2,"reference_value_missing":1,"reference_id_absent":1})
        self.assertEqual([x["common_total"] for x in m],[18,25,21])
        self.assertEqual([x["mean_delta"] for x in m],[0,1.75,0.75])
        self.assertEqual([x["reference_metrics"]["mae"] for x in m],[1.5,1.5,1.5])
        self.assertAlmostEqual(m[0]["reference_metrics"]["rmse"],math.sqrt(4.5))
        self.assertEqual([x["reference_metrics"]["relative_count"] for x in m],[1,1,1])
        self.assertAlmostEqual(m[0]["reference_metrics"]["mean_absolute_relative_error"],3/13)
        self.assertEqual([x["available_n"] for x in m],[5,5,6])
        self.assertIsNone(r["rows"][2]["spread"])
        self.assertEqual(r["rows"][0]["stable_id"],"001")
    def test_reference_optional_and_intensive(self):
        p=args(False);p["config"]["semantics"]="intensive"
        r=comparison(**p)["result"]
        self.assertIsNone(r["sample"]["reference_scored_n"])
        self.assertTrue(all(m["reference_metrics"] is None and m["common_total"] is None for m in r["models"]))
        self.assertTrue(any("not accuracy" in x for x in r["limitations"]))
    def test_exact_reopen_and_modified_inputs(self):
        p=args();a=comparison(**p)
        self.assertEqual(reopen(**p,evidence=a["evidence_json"]),a)
        for key in ("raw","reference_raw"):
            other=copy.deepcopy(p)
            other[key]=other[key].replace("001,","101,",1)
            with self.assertRaisesRegex(ValueError,"differs"):reopen(**other,evidence=a["evidence_json"])
        bad=json.loads(a["evidence_json"]);bad["sample"]["common_n"]=999
        with self.assertRaisesRegex(ValueError,"seal mismatch"):reopen(**p,evidence=json.dumps(bad))
    def test_comparability_and_reference_confirmation(self):
        for k in ("quantity","unit","period","support","semantics"):
            p=args();p["config"]["reference"][k]="different"
            with self.assertRaisesRegex(ValueError,"exactly match"):comparison(**p)
        p=args();p["config"]["reference"]["confirmed"]=False
        with self.assertRaisesRegex(ValueError,"Confirm reference"):comparison(**p)
        p=args();p["config"]["confirmed"]=False
        with self.assertRaisesRegex(ValueError,"Confirm scenario"):comparison(**p)
        p=args();p["config"]["reference"]=None
        with self.assertRaisesRegex(ValueError,"together"):comparison(**p)
    def test_missing_duplicates_and_malformed(self):
        p=args();p["raw"]+="001,1,2,3\n"
        with self.assertRaisesRegex(ValueError,"Duplicate"):comparison(**p)
        for token in ("NaN","-1","Infinity","not-a-number"):
            p=args();p["raw"]=p["raw"].replace("001,10","001,"+token)
            with self.assertRaises(ValueError):comparison(**p)
        p=args();p["config"]["columns"]=["base","blend","blend"]
        with self.assertRaisesRegex(ValueError,"distinct"):comparison(**p)
    def test_no_common_and_no_reference_match(self):
        p=args();p["raw"]="id,base,alternative,blend\nA,1,,2\nB,,3,2\n";r=comparison(**p)["result"]
        self.assertEqual(r["sample"]["common_n"],0)
        self.assertTrue(all(m["mean_delta"] is None and m["reference_metrics"]["mae"] is None for m in r["models"]))
        p=args();p["reference_raw"]="ref_id,observed\n999,10\n";r=comparison(**p)["result"]
        self.assertEqual(r["sample"]["reference_scored_n"],0)
        self.assertTrue(all(m["reference_metrics"]["mae"] is None for m in r["models"]))
    def test_spreadsheet_formula_safe_and_declared_independence(self):
        p=args();p["raw"]=p["raw"].replace("001,","=1+1,");p["reference_raw"]=p["reference_raw"].replace("001,","=1+1,");p["config"]["reference"]["relationship"]="independent"
        r=comparison(**p);records=list(csv.DictReader(io.StringIO(r["csv"])))
        self.assertTrue(any(v["stable_id"]=="'=1+1" for v in records))
        self.assertTrue(any("user-declared" in x for x in r["result"]["limitations"]))
