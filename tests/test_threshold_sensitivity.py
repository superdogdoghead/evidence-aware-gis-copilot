from copy import deepcopy
import csv
import io
import json
from tempfile import TemporaryDirectory
import unittest

from generic_example import example
from generic_foundation import digest
from generic_snapshot import snapshot
from generic_threshold_sensitivity import compare_thresholds, reopen_report, csv_rows, geojson_features
from generic_workspace import LocalResearch

STRICT = dict(min_area_m2=4, iou=.95, larger_fraction=.95, smaller_fraction=.9)
LOOSE = dict(min_area_m2=4, iou=.2, larger_fraction=.3, smaller_fraction=.05)


class ThresholdSensitivityTests(unittest.TestCase):
    def setUp(self):
        self.bundles, self.config = example(intervals=([(0,10),(20,30),(40,50)],[(0,10),(20,27),(27,29)]))
        self.config["mapping"]["mappings"] = []
        self.s = snapshot(self.bundles,self.config,"Known synthetic geometry")

    def test_same_population_and_edge_counts(self):
        r=compare_thresholds(self.bundles,self.s,[STRICT,LOOSE])
        self.assertEqual(len(r["alternatives"]),2)
        baseline=r["baseline"]
        for a in r["alternatives"]:
            self.assertEqual(a["raw_intersections"], baseline["raw_intersections"])
            self.assertEqual(a["layers"]["primary"]["in_scope"],3)
            self.assertEqual(len(a["features"]),6)
            self.assertEqual(a["edges"], a["edge_counts"].get("retained",0)+a["edge_counts"].get("added",0))
            self.assertEqual(baseline["edges"], a["edge_counts"].get("retained",0)+a["edge_counts"].get("removed",0))
            self.assertEqual(sum(f["count"] for f in a["transitions"]),6)
            self.assertEqual(sum(a["feature_counts"].values()),6)
        strict=r["alternatives"][0]
        self.assertLess(strict["edges"],baseline["edges"])
        self.assertGreater(strict["no_candidate"],baseline["no_candidate"])
        self.assertTrue(any(f["status"]=="removed" for f in strict["features"]))
        self.assertTrue(all(f["uid"] and "source_id" in f for f in strict["features"]))

    def test_or_rule_survives_iou_only_change(self):
        r=compare_thresholds(self.bundles,self.s,[{**self.config["rule"],"iou":.95}])
        self.assertEqual(r["baseline"]["edges"],r["alternatives"][0]["edges"])
        self.assertEqual(r["alternatives"][0]["edge_counts"].get("removed",0),0)

    def test_rule_limits_fixed_area_finite(self):
        for rules in [[],[self.config["rule"]],[STRICT,STRICT],[STRICT]*4,
                      [{**STRICT,"iou":float("inf")}],[{**STRICT,"smaller_fraction":.99}],
                      [{**STRICT,"min_area_m2":8}],[{**STRICT,"iou":True}]]:
            with self.subTest(rules=rules):
                with self.assertRaises(ValueError): compare_thresholds(self.bundles,self.s,rules)

    def test_reopen_integrity_recomputation(self):
        r=compare_thresholds(self.bundles,self.s,[STRICT])
        self.assertEqual(r,reopen_report(self.bundles,self.s,json.loads(json.dumps(r))))
        modified=deepcopy(r);modified["alternatives"][0]["edges"]+=1
        with self.assertRaisesRegex(ValueError,"integrity"): reopen_report(self.bundles,self.s,modified)
        modified["sha256"]=digest({k:v for k,v in modified.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"differs"): reopen_report(self.bundles,self.s,modified)
        other=snapshot(self.bundles,{**self.config,"rule":STRICT},"Known synthetic geometry")
        with self.assertRaisesRegex(ValueError,"baseline mismatch"): reopen_report(self.bundles,other,r)

    def test_source_mismatch_and_csv(self):
        r=compare_thresholds(self.bundles,self.s,[STRICT])
        other,_=example(intervals=([(0,10)],[(0,10)]))
        with self.assertRaisesRegex(ValueError,"Stale snapshot"):
            compare_thresholds(other,self.s,[STRICT])
        f=list(csv.DictReader(io.StringIO(csv_rows(r,"features"))))
        e=list(csv.DictReader(io.StringIO(csv_rows(r,"edges"))))
        self.assertEqual(len(f),6)
        self.assertTrue(all(row["evidence_sha256"]==r["sha256"] for row in f+e))
        self.assertEqual(len(e),r["baseline"]["edges"])
        geo=json.loads(geojson_features(self.bundles,r,"S1"))
        self.assertEqual(len(geo["features"]),6)
        self.assertEqual(len({f["id"] for f in geo["features"]}),6)
        self.assertTrue(all(f["properties"]["evidence_sha256"]==r["sha256"] for f in geo["features"]))
        with self.assertRaisesRegex(ValueError,"valid sensitivity scheme"):
            geojson_features(self.bundles,r,"bad")

    def test_local_api_stale_and_reviews_not_mutated(self):
        with TemporaryDirectory() as d:
            local=LocalResearch(d);local.files.bundles=self.bundles;local.current=self.s
            draft=dict(objective=self.s["objective"],rows=[],rule=self.config["rule"],scopes=self.config["scopes"])
            data=dict(snapshot=self.s["sha256"],draft=draft,rules=[STRICT])
            r=local.act("threshold_sensitivity",data)["report"]
            self.assertIs(local.current,self.s)
            p={**data,"report_sha256":r["sha256"],"kind":"json"}
            self.assertEqual(json.loads(local.act("threshold_export",p)["text"]),r)
            with self.assertRaisesRegex(ValueError,"Stale sensitivity schemes"):
                local.act("threshold_export",{**p,"rules":[LOOSE]})
            with self.assertRaisesRegex(ValueError,"Stale sensitivity baseline configuration"):
                local.act("threshold_export",{**p,"draft":{**draft,"rule":STRICT}})
            self.assertEqual(local.act("threshold_reopen",{**data,"text":json.dumps(r)})["report"],r)
            local.act("dirty",{})
            with self.assertRaisesRegex(ValueError,"Stale sensitivity baseline"):
                local.act("threshold_export",p)


if __name__=="__main__": unittest.main()
