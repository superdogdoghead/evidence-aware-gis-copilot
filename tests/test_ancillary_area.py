import copy
import csv
import io
import json
import math
import unittest
from generic_ancillary_area import compare_ancillary, export_comparison, reopen_comparison
from generic_point_review import _sha

X,Y=4321000,3210000
def box(i,y=0):
    x=X+i*100; y=Y+y*100
    return [[x,y],[x+100,y],[x+100,y+100],[x,y+100],[x,y]]
def feature(id,ring,properties=None):
    return {"type":"Feature","id":id,"geometry":{"type":"Polygon","coordinates":[ring]},"properties":properties or {}}
def collection(features):
    return {"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3035"}},"features":features}
def inputs():
    source=collection([feature("S1",[[X,Y],[X+100,Y],[X+200,Y],[X+300,Y],[X+300,Y+100],[X+200,Y+100],[X+100,Y+100],[X,Y+100],[X,Y]],{"people":120})])
    target=collection([feature("T1",box(0)),feature("T2",box(1))])
    aux=collection([feature("A1",box(0),{"weight":1}),feature("A2",box(1),{"weight":3}),feature("A3",box(2),{"weight":4})])
    cfg={"source_crs":"EPSG:3035","target_crs":"EPSG:3035","ancillary_crs":"EPSG:3035",
         "field":"people","semantics":"additive_total","value_unit":"people","weight_mode":"density",
         "weight_field":"weight","weight_unit":"relative unit","coverage_mode":"complete_classification",
         "metadata_reference":"Synthetic 100 m support; three cell densities","confirmed":True}
    return source,target,aux,cfg
def payload(args):
    a,b,c,d=args
    return dict(source_raw=json.dumps(a),target_raw=json.dumps(b),ancillary_raw=json.dumps(c),config=d)
def run(args):return compare_ancillary(**payload(args))

class TestAncillaryArea(unittest.TestCase):
    def assert_est(self, actual, expected):
        self.assertAlmostEqual(actual,expected,places=5)

    def test_hand_count_full_source_denominator_and_partial_targets(self):
        r=run(inputs());t=r["totals"]
        self.assert_est(t["uniform_allocated"],80)
        self.assert_est(t["uniform_residual"],40)
        self.assert_est(t["ancillary_allocated"],60)
        self.assert_est(t["ancillary_residual"],60)
        self.assert_est(r["targets"][0]["ancillary_estimate"],15)
        self.assert_est(r["targets"][1]["ancillary_estimate"],45)
        self.assertTrue(abs(t["ancillary_conservation_error"])<=t["tolerance"])
        self.assertEqual(len(r["source_ancillary_fragments"]),3)
        self.assertEqual(len(r["triple_intersections"]),2)
        self.assert_est(r["sources"][0]["weighted_support_fraction"],0.5)

    def test_density_scale_and_uniform_equivalence(self):
        args=inputs()
        for f in args[2]["features"]: f["properties"]["weight"]*=20
        a,b=run(inputs()),run(args)
        self.assert_est(a["totals"]["ancillary_allocated"],b["totals"]["ancillary_allocated"])
        for f in args[2]["features"]:f["properties"]["weight"]=1
        b=run(args)
        self.assert_est(b["totals"]["ancillary_allocated"],b["totals"]["uniform_allocated"])

    def test_incomplete_classification_block_and_explicit_sparse(self):
        args=inputs();args[2]["features"].pop()
        with self.assertRaisesRegex(ValueError,"Incomplete ancillary classification"):run(args)
        args[3]["coverage_mode"]="documented_outside_zero"
        r=run(args)
        self.assert_est(r["totals"]["ancillary_allocated"],120)
        self.assert_est(r["totals"]["ancillary_residual"],0)
        self.assertGreater(r["totals"]["unclassified_area_m2"],0)
        self.assert_est(r["sources"][0]["classified_fraction"],2/3)

    def test_mask_and_zero_density(self):
        args=inputs();args[2]["features"].pop()
        args[3].update(coverage_mode="documented_outside_zero",weight_mode="mask",weight_field=None,weight_unit="1")
        r=run(args);self.assert_est(r["targets"][0]["ancillary_estimate"],60)
        args=inputs();args[2]["features"][0]["properties"]["weight"]=0
        r=run(args);self.assertEqual(r["targets"][0]["ancillary_estimate"],0)
        for f in args[2]["features"]:f["properties"]["weight"]=0
        with self.assertRaisesRegex(ValueError,"Zero ancillary weight"):run(args)
        args[0]["features"][0]["properties"]["people"]=0
        r=run(args);self.assertEqual(r["totals"]["ancillary_allocated"],0)
        self.assertIsNone(r["sources"][0]["weighted_support_fraction"])

    def test_missing_invalid_density(self):
        for value in (None,True,"2",-1,float("inf")):
            args=inputs();args[2]["features"][0]["properties"]["weight"]=value
            with self.assertRaises(ValueError):run(args)

    def test_overlap_duplicate_and_crs(self):
        args=inputs();args[2]["features"].append(feature("A4",box(0),{"weight":1}))
        with self.assertRaisesRegex(ValueError,"ancillary overlap"):run(args)
        args=inputs();args[2]["features"][1]["id"]="A1"
        with self.assertRaisesRegex(ValueError,"Duplicate ancillary ID"):run(args)
        args=inputs();args[3]["ancillary_crs"]="EPSG:4326"
        with self.assertRaisesRegex(ValueError,"conflicts"):run(args)

    def test_target_outside_is_null_and_geojson_readback(self):
        args=inputs();args[1]["features"].append(feature("T3",box(4)))
        r=run(args);self.assertIsNone(r["targets"][2]["ancillary_estimate"])
        self.assertIsNone(r["targets"][2]["uniform_estimate"])
        out=export_comparison(r);g=json.loads(out["target_geojson"])
        self.assertIsNone(g["features"][2]["properties"]["difference"])
        rows=list(csv.DictReader(io.StringIO(out["csv"])))
        self.assertTrue(all(x["audit_sha256"]==r["sha256"] for x in rows))
        self.assertEqual(len(rows),len(r["sources"])+len(r["targets"])+len(r["edges"]))
        for f in g["features"]:
            self.assertEqual(f["properties"]["audit_sha256"],r["sha256"])

    def test_reopen_binds_raw_bytes_config_and_tampering(self):
        p=payload(inputs());r=compare_ancillary(**p);out=export_comparison(r)
        self.assertEqual(out,reopen_comparison(p,out["evidence_json"]))
        changed={**p,"source_raw":p["source_raw"]+" "}
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_comparison(changed,out["evidence_json"])
        changed={**p,"config":{**p["config"],"metadata_reference":"Changed"}}
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_comparison(changed,out["evidence_json"])
        r["totals"]["ancillary_allocated"]=999
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):reopen_comparison(p,json.dumps(r))

    def test_partial_target_explicitly_not_complete(self):
        args=inputs()
        # Align the target extension on existing source edge; one extra cell lies outside.
        args[1]["features"]=[feature("T-wide",[[X+200,Y],[X+300,Y],[X+400,Y],[X+400,Y+100],[X+300,Y+100],[X+200,Y+100],[X+200,Y]])]
        r=run(args);row=r["targets"][0]
        self.assertEqual(row["comparison_status"],"partial_source_support")
        self.assert_est(row["coverage_fraction"],0.5)
        self.assert_est(row["ancillary_estimate"],60)
        g=json.loads(export_comparison(r)["target_geojson"])["features"][0]["properties"]
        self.assertEqual(g["status"],"partial_source_support")
        self.assert_est(g["source_coverage_fraction"],0.5)

    def test_refusal_of_unconfirmed_and_nonadditive(self):
        for name,value in (("confirmed",False),("metadata_reference",""),("semantics","rate"),("coverage_mode","unknown")):
            args=inputs();args[3][name]=value
            with self.assertRaises(ValueError):run(args)

    def test_duplicate_json_keys(self):
        p=payload(inputs());p["ancillary_raw"]=p["ancillary_raw"].replace('"type": "FeatureCollection"','"type":"FeatureCollection","type": "FeatureCollection"',1)
        with self.assertRaisesRegex(ValueError,"ambiguous JSON"):compare_ancillary(**p)
