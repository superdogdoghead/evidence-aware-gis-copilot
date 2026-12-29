import json,base64,unittest,copy
from generic_grid_support import reconstruct_grid
from generic_grid_allocation_workflow import grid_binding
from generic_grid_cross_scale import reconcile,reopen
from generic_point_review import _sha
C={"crs":"EPSG:3035","size_m":100,"origin_x":0,"origin_y":0,"position":"center","metadata_reference":"test grid","confirmed":True}
M={"encoding":"utf-8-sig","delimiter":";","decimal":".","id_field":"id","x_field":"x","y_field":"y","value_field":"count","missing_tokens":["NA"],"zero_tokens":["-"],"scope":[43210,32100,43214,32102],"confirmed":True}
D=b"id;x;y;count\n001;4321050;3210050;5\n002;4321150;3210050;-\n003;4321050;3210150;NA\n004;4321250;3210050;7\n"
def make(data=D,**kwargs):return json.dumps({"schema":"documented-grid-csv/1","csv_base64":base64.b64encode(data).decode(),"mapping":{**M,**kwargs}})
def inputs():
    raw=make();cc={**C,"size_m":200}
    coarse=make(b"id;x;y;count\nc1;4321100;3210100;8\nc2;4321300;3210100;10\n",scope=None)
    return dict(fine_raw=raw,fine_config=C,fine_binding=grid_binding(reconstruct_grid(raw,C)),coarse_raw=coarse,coarse_config=cc,agreement={"indicator":"test","unit":"items","date":"2020","reference":"test","confirmed":True})
class TestCrossScale(unittest.TestCase):
    def test_exact_counts_differences(self):
        r=reconcile(**inputs()); e=r["result"];a,b=e["groups"]
        self.assertEqual((a["expected"],a["published"],a["reported_missing"],a["unpublished"],a["zero"],a["positive"]),(4,2,1,1,1,1))
        self.assertEqual((b["expected"],b["published"],b["unpublished"]),(4,1,3))
        self.assertEqual((a["fine_published_total"],a["official_coarse_value"],a["published_difference"]),(5,8,-3))
        self.assertEqual((e["totals"]["fine_published_total"],e["totals"]["official_coarse_total"],e["totals"]["comparable_difference"]),(12,18,-6))
        self.assertEqual(r,reopen(inputs(),r["evidence_json"]))
        self.assertEqual(e["sha256"],_sha({k:v for k,v in e.items() if k!="sha256"}))
    def test_partial_or_no_coarse(self):
        p=inputs();p["coarse_raw"]=None
        e=reconcile(**p)["result"];self.assertIsNone(e["totals"]["official_coarse_total"]);self.assertIsNone(e["totals"]["comparable_difference"])
        p["coarse_raw"]=make(b"id;x;y;count\nc1;4321100;3210100;8\n",scope=None)
        e=reconcile(**p)["result"];self.assertIsNone(e["totals"]["official_coarse_total"]);self.assertEqual(e["totals"]["comparable_difference"],-3)
    def test_invalid_coarse_scope_and_crs(self):
        for opt in ({"size_m":150},{"size_m":100},{"size_m":300},{"origin_x":50},{"crs":"EPSG:4326"},{"confirmed":False}):
            p=inputs();p["coarse_config"]={**p["coarse_config"],**opt}
            with self.subTest(opt=opt),self.assertRaises(ValueError):reconcile(**p)
    def test_no_scope_and_stale(self):
        p=inputs();p["fine_raw"]=make(scope=None);p["fine_binding"]=grid_binding(reconstruct_grid(p["fine_raw"],C))
        with self.assertRaisesRegex(ValueError,"rectangle"):reconcile(**p)
        p=inputs();r=reconcile(**p);p["coarse_raw"]=make(b"id;x;y;count\nc1;4321100;3210100;9\n",scope=None)
        with self.assertRaises(ValueError):reopen(p,r["evidence_json"])
        p=inputs();p["fine_raw"]=make(D.replace(b";5",b";6"))
        with self.assertRaisesRegex(ValueError,"binding"):reconcile(**p)
    def test_outside_and_pair_requires_target(self):
        p=inputs();p["coarse_raw"]=make(b"id;x;y;count\nc3;4321500;3210100;8\n",scope=None)
        with self.assertRaisesRegex(ValueError,"outside"):reconcile(**p)
        p=inputs();p["paired_evidence"]="{}"
        with self.assertRaisesRegex(ValueError,"Both"):reconcile(**p)

    def test_imported_pair_bound_to_original_geometry_and_value(self):
        from generic_ancillary_area import compare_ancillary
        from generic_observation_validation import validate
        from test_observation_validation import cfg
        p=inputs();checked=reconstruct_grid(p["fine_raw"],C);source=checked["support_json"];g=json.loads(source)
        target=json.dumps({**g,"features":g["features"][:2]});aux=json.dumps({**g,"features":[{**f,"properties":{}} for f in g["features"]]})
        alloc=dict(source_raw=source,target_raw=target,ancillary_raw=aux,config={"source_crs":"EPSG:3035","target_crs":"EPSG:3035","ancillary_crs":"EPSG:3035","field":"count","semantics":"additive_total","value_unit":"items","weight_mode":"mask","weight_field":None,"weight_unit":"1","coverage_mode":"complete_classification","metadata_reference":"synthetic","confirmed":True})
        req=dict(mode="weighted",payload=alloc,expected_sha=compare_ancillary(**alloc)["sha256"],observation_raw="id,observed\\n001,5\\n002,0\\n",config=cfg(variant="both",estimate_unit="items",observation_unit="items"))
        # Explicit literal newlines in fixture.
        req["observation_raw"]=req["observation_raw"].replace("\\n","\\n".encode().decode("unicode_escape"))
        pair=validate(**req)["evidence_json"];p.update(paired_evidence=pair,target_raw=target)
        r=reconcile(**p);a,b=r["result"]["groups"]
        self.assertEqual(a["paired_metrics"]["uniform"]["scored"],2);self.assertEqual(a["paired_metrics"]["uniform"]["relative_count"],1)
        self.assertEqual(b["pair_status_counts"],{"no_pair_target":1})
        self.assertEqual(r,reopen(p,r["evidence_json"]))
        with self.assertRaisesRegex(ValueError,"target bytes"):reconcile(**{**p,"target_raw":target+" "})
        bad=json.loads(pair);bad["rows"][0]["observed"]=99;bad["sha256"]=_sha({k:v for k,v in bad.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"observation value"):reconcile(**{**p,"paired_evidence":json.dumps(bad)})
