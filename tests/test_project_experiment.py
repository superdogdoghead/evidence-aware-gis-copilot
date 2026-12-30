import json
import unittest
from copy import deepcopy
from hashlib import sha256
from generic_foundation import digest
from generic_review_project import synthetic_payload
from generic_point_review import analyze_points
from project_experiment import record,replay,compare,validate,runtime
from project_workbench import profile_source,seal_manifest,reopen_manifest

class TestExperimentHandoff(unittest.TestCase):
    def setUp(self):
        p=synthetic_payload("point")
        self.config={k:v for k,v in p.items() if not k.endswith("collection")}
        self.files=[dict(name=n,text=json.dumps(p[k])) for n,k in
                    [("points.geojson","point_collection"),("polygons.geojson","polygon_collection")]]
        self.refs=[sha256(f["text"].encode()).hexdigest() for f in self.files]
        self.base=p
    def make(self,radius=0,note="original note"):
        cfg={**self.config,"radius_m":radius}
        out=analyze_points(**{**self.base,**cfg})
        return record(dict(files=self.files,sources=self.refs,config=cfg,audit_sha256=out["sha256"],
                           review_notes={"point-000001":note},ui=dict(filter="all",selected="point-000001",secondary=None)))
    def resigned(self,exp):
        exp["sha256"]=digest({k:v for k,v in exp.items() if k!="sha256"})
        return exp
    def test_exact_replay_and_comparison(self):
        a,b=self.make(0,"initial"),self.make(50,"alternate")
        d=compare(a,b);self.assertEqual(d["parameters"],{"radius_m":[0,50]})
        self.assertGreater(d["changed_count"],0)
        self.assertEqual(d["note_counts"],[1,1])
        for ex,note in [(a,"initial"),(b,"alternate")]:
            result=replay(dict(files=self.files,experiment=ex))
            self.assertEqual(result["result"]["sha256"],ex["review_project"]["audit_sha256"])
            self.assertEqual(result["project"]["review_notes"]["point-000001"],note)
            self.assertEqual(result["experiment_sha256"],ex["sha256"])
        self.assertNotEqual(a["review_project"]["audit_sha256"],b["review_project"]["audit_sha256"])
        self.assertNotIn('"coordinates"',json.dumps(a))
    def test_same_name_changed_bytes_and_false_audit(self):
        a=self.make();bad=deepcopy(self.files);bad[0]["text"]+=" "
        with self.assertRaisesRegex(ValueError,"SHA-256 mismatch"):replay(dict(files=bad,experiment=a))
        payload=dict(files=self.files,sources=self.refs,config=self.config,audit_sha256="0"*64,
                     review_notes={},ui=dict(filter="all",selected=None,secondary=None))
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):record(payload)
    def test_tamper_even_if_resealed(self):
        a=self.make();bad=deepcopy(a);bad["categories"]="U"*len(bad["categories"])
        with self.assertRaisesRegex(ValueError,"integrity"):validate(bad)
        self.resigned(bad)
        with self.assertRaisesRegex(ValueError,"category sequence"):replay(dict(files=self.files,experiment=bad))
        bad=deepcopy(a);bad["runtime"]["python"]="0.0.0";self.resigned(bad)
        with self.assertRaisesRegex(ValueError,"version differs"):replay(dict(files=self.files,experiment=bad))
        with self.assertRaisesRegex(ValueError,"identical ordered"):compare(a,bad)
    def test_workbench_seal_binds_experiment(self):
        ex=self.make();codes=ex["categories"]
        runs=[dict(task="point",sources=self.refs,result_sha256=ex["review_project"]["audit_sha256"],method_sha256="c"*64,
                   counts=dict(points=len(codes),eligible=codes.count("E"),review=codes.count("R"),unmatched=codes.count("U"),invalid=codes.count("I")),experiment=ex)]
        body=dict(schema="gis-workbench/1",project_id="a"*32,title="Two runs",sources=list(map(profile_source,self.files)),runs=runs)
        self.assertEqual(reopen_manifest(seal_manifest(body))["runs"],runs)
        x=deepcopy(body);x["runs"][0]["result_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"disagrees"):seal_manifest(x)
        x=deepcopy(body);x["runs"][0]["task"]="polygon"
        with self.assertRaises(ValueError):seal_manifest(x)
    def test_isolated_note_revisions(self):
        a,b=self.make(0,"old"),self.make(0,"new")
        self.assertEqual(a["review_project"]["audit_sha256"],b["review_project"]["audit_sha256"])
        self.assertNotEqual(a["sha256"],b["sha256"])
        self.assertEqual(compare(a,b)["changed_count"],0)

if __name__=="__main__":unittest.main()
