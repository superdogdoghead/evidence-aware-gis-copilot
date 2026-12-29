import base64, json, hashlib, unittest
from generic_grid_support import reconstruct_grid
from generic_grid_allocation_workflow import grid_binding,run_workflow,reopen_workflow
from generic_point_review import _sha
C={"crs":"EPSG:3035","size_m":100,"origin_x":0,"origin_y":0,"position":"center","metadata_reference":"test metadata","confirmed":True}
M={"encoding":"utf-8-sig","delimiter":";","decimal":",","id_field":"id","x_field":"x","y_field":"y","value_field":"count","missing_tokens":["","NA"],"zero_tokens":["-"],"scope":[43210,32100,43214,32101],"confirmed":True}
D=b"id;x;y;count;other\n001;4321050;3210050;12,5;A\n002;4321150;3210050;-;B\n003;4321250;3210050;NA;C\n"
def make(data=D,**kwargs): return json.dumps({"schema":"documented-grid-csv/1","csv_base64":base64.b64encode(data).decode(),"mapping":{**M,**kwargs}})
class CSVGridTests(unittest.TestCase):
    def test_exact_hash_support(self):
        raw=make();r=reconstruct_grid(raw,C);e=r["evidence"];s=json.loads(r["support_json"]);cv=e["csv_conversion"]
        self.assertEqual((cv["eligible_cells"],cv["reported_missing_cells"],cv["unpublished_cells"],cv["expected_cells"]),(2,1,1,4))
        self.assertEqual([x["id"] for x in s["features"]],["001","002"])
        self.assertEqual([x["properties"]["count"] for x in s["features"]],[12.5,0])
        self.assertEqual(cv["csv_bytes_sha256"],hashlib.sha256(D).hexdigest())
        self.assertEqual(e["source_raw_sha256"],hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(e["sha256"],_sha({k:v for k,v in e.items() if k!="sha256"}))
        self.assertEqual(cv["unpublished"][0]["native_bounds_xy"],[4321300,3210000,4321400,3210100])
        self.assertEqual(r,reconstruct_grid(raw,C))
    def test_missing_scope_unknown(self):
        cv=reconstruct_grid(make(scope=None),C)["evidence"]["csv_conversion"]
        self.assertIsNone(cv["unpublished_cells"]); self.assertIsNone(cv["expected_cells"])
    def test_duplicate_rows_even_if_missing(self):
        for d in (D+b"004;4321250;3210050;NA;Z\n",D+b"001;4321350;3210050;NA;Z\n"):
            with self.assertRaisesRegex(ValueError,"duplicate"):reconstruct_grid(make(d),C)
    def test_strict_codes_and_mapping(self):
        for opts in ({"confirmed":False},{"missing_tokens":[]},{"zero_tokens":[]},{"id_field":"x"},{"delimiter":","},{"scope":[43210,32100,43211,32101]},{"scope":[0,0,10001,1]}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):reconstruct_grid(make(**opts),C)
    def test_strict_coordinate_and_crs(self):
        with self.assertRaises(ValueError):reconstruct_grid(make(D.replace(b"4321050",b"4321050,01")),C)
        with self.assertRaises(ValueError):reconstruct_grid(make(),{**C,"crs":"EPSG:4326"})
    def test_workflow_binds_original_csv(self):
        raw=make();g=reconstruct_grid(raw,C);doc=json.loads(g["support_json"]);target=json.dumps({**doc,"features":[doc["features"][0]]})
        payload={"grid_raw":raw,"grid_config":C,"checked_binding":grid_binding(g),"target_raw":target,"allocation_config":{"method":"uniform","field":"count","semantics":"additive_total","unit":"items","target_crs":"EPSG:3035","confirmed":True,"ancillary":None}}
        r=run_workflow(**payload);self.assertAlmostEqual(r["result"]["downstream_result"]["targets"][0]["allocated"],12.5)
        self.assertEqual(r,reopen_workflow(payload,r["evidence_json"]))
        with self.assertRaises(ValueError):run_workflow(**{**payload,"grid_raw":make(D.replace(b";A",b";X"))})
