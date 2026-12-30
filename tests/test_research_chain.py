import copy,base64,io,json,unittest
from zipfile import ZipFile
from generic_research_chain import compare
from generic_research_bundle import digest
from generic_controlled_grid_benchmark import run_controlled
from generic_point_review import _sha
from test_controlled_grid_benchmark import args,raster
from test_grid_cross_scale import make

def wrap(p):
    return {"payload":p,"expected_sha256":run_controlled(**p)["result"]["sha256"]}
def parents():
    a=args();b=copy.deepcopy(a)
    b["raster_base64"]=raster([[2,1,1,1],[3,1,4,1]])
    b["raster_config"]["metadata_reference"]="Second synthetic weight"
    return wrap(a),wrap(b)

class ResearchChainTests(unittest.TestCase):
    def test_complete_slots_parent_binding_and_package(self):
        a,b=parents();result=compare(a,b,True);r=result["result"]
        self.assertEqual(r["sha256"],_sha({k:v for k,v in r.items() if k!="sha256"}))
        self.assertEqual(r["scenario"]["sample"]["roster_n"],8)
        self.assertEqual(r["scenario"]["sample"]["common_n"],3)
        self.assertEqual(r["scenario"]["sample"]["reference_scored_n"],3)
        self.assertEqual(r["scenario"]["config"]["reference"]["relationship"],"same_source")
        self.assertEqual([x["sha256"] for x in r["parents"]],[a["expected_sha256"],b["expected_sha256"]])
        byid={c["slot_id"]:c for c in r["support"]["slots"]}
        for row in r["scenario"]["rows"]:
            c=byid[row["stable_id"]]
            if c["published_value"] is None:
                self.assertEqual(row["values"],[None]*3);self.assertIsNone(row["observation"])
            else:self.assertEqual(row["observation"],c["published_value"])
        self.assertEqual(r["interval"]["config"]["kind"],"sensitivity_range")
        self.assertEqual(r["interval"]["sample"]["roster_n"],8)
        self.assertEqual(r["interval"]["sample"]["common_n"],3)
        self.assertIsNone(r["interval"]["sample"]["reference_scored_n"])
        with ZipFile(io.BytesIO(base64.b64decode(result["bundle_base64"]))) as z:
            self.assertIsNone(z.testzip())
            m=json.loads(z.read("manifest.json"));self.assertFalse(m["raw_inputs_included"])
            self.assertEqual(set(z.namelist()),set(m["artifacts"])|{"manifest.json"})
            for name,v in m["artifacts"].items():self.assertEqual(digest(z.read(name)),v["sha256"])
            self.assertEqual(json.loads(z.read("chain.json")),r)
            for i,name in enumerate(("A","B")):
                with ZipFile(io.BytesIO(z.read("parents/"+name+".zip"))) as p:
                    self.assertEqual(json.loads(p.read("manifest.json"))["result_sha256"],r["parents"][i]["sha256"])
        self.assertEqual(compare(a,b,True,result["evidence_json"]),result)
    def test_sensitivity_must_be_explicit_and_never_coverage(self):
        a,b=parents();result=compare(a,b,False);r=result["result"]
        self.assertIsNone(r["interval"])
        with ZipFile(io.BytesIO(base64.b64decode(result["bundle_base64"]))) as z:self.assertNotIn("interval/evidence.json",z.namelist())
        self.assertRaisesRegex(ValueError,"Explicit",compare,a,b,"false")
        self.assertRaisesRegex(ValueError,"differs",compare,a,b,True,result["evidence_json"])
    def test_distinct_bindings_and_wrong_sources(self):
        a,b=parents()
        self.assertRaisesRegex(ValueError,"identical",compare,a,a,False)
        p=copy.deepcopy(a["payload"]);p["raster_config"]["metadata_reference"]="Only renamed"
        self.assertRaisesRegex(ValueError,"Distinct weight",compare,a,wrap(p),False)
        for key,val in (("unit","kWh"),("date","2021"),("reference","Other source"),("indicator","Other indicator")):
            p=copy.deepcopy(b);p["payload"]["reconciliation"]["agreement"][key]=val
            self.assertRaisesRegex(ValueError,"Different original",compare,a,p,False)
        p=copy.deepcopy(b);p["payload"]["reconciliation"]["fine_config"]["size_m"]="200"
        self.assertRaisesRegex(ValueError,"Different original",compare,a,p,False)
        p=copy.deepcopy(b);p["payload"]["reconciliation"]["coarse_raw"]=None
        self.assertRaisesRegex(ValueError,"Different original",compare,a,p,False)
    def test_tampered_parent_or_chain(self):
        a,b=parents()
        stale=copy.deepcopy(b);stale["payload"]["raster_config"]["metadata_reference"]="Changed source"
        self.assertRaisesRegex(ValueError,"fingerprint",compare,a,stale,False)
        result=compare(a,b,False);changed=json.loads(result["evidence_json"]);changed["support"]["totals"]["expected"]=2
        self.assertRaisesRegex(ValueError,"seal mismatch",compare,a,b,False,json.dumps(changed))
        changed["sha256"]=_sha({k:v for k,v in changed.items() if k!="sha256"})
        self.assertRaisesRegex(ValueError,"differs",compare,a,b,False,json.dumps(changed))
