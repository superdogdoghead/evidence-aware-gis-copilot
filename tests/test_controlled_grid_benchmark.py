import base64,json,unittest,copy,math
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
import numpy as np
from test_grid_cross_scale import inputs,make
from generic_controlled_grid_benchmark import run_controlled,reopen_controlled,controlled_sources
from generic_point_review import _sha
from generic_observation_validation import _hash
def raster(values=None,nodata=None):
    a=np.ones((2,4),dtype="float32") if values is None else np.array(values,dtype="float32")
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",width=4,height=2,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(4321000,3210200,100,100),nodata=nodata) as ds:ds.write(a,1)
        return base64.b64encode(mem.read()).decode("ascii")
def args():
    return {"reconciliation":inputs(),"raster_base64":raster([[1,1,1,1],[1,3,2,1]]),
            "raster_config":{"raster_crs":"EPSG:3035","band":1,"weight_mode":"density","weight_unit":"relative density","metadata_reference":"synthetic weights independent of published values","not_fitted":True,"confirmed":True}}
class ControlledBenchmarkTests(unittest.TestCase):
    def test_exact_published_support_and_pair(self):
        p=args();r=run_controlled(**p);e=r["result"];a=e["controlled_benchmark"];sources=json.loads(r["source_geojson"]);targets=json.loads(r["target_geojson"]);pair=json.loads(r["paired_json"])
        self.assertEqual(len(targets["features"]),3);self.assertEqual({f["id"] for f in targets["features"]},{"001","002","004"})
        self.assertTrue(all(set(f["properties"])=={"coarse_key"} for f in targets["features"]))
        self.assertEqual(sum(f["properties"]["published_fine_total"] for f in sources["features"]),12)
        self.assertEqual(e["totals"]["official_coarse_total"],18);self.assertEqual(a["balance"]["source_total"],12)
        self.assertAlmostEqual(a["balance"]["uniform"]["allocated"],12);self.assertAlmostEqual(a["balance"]["auxiliary"]["allocated"],12)
        self.assertEqual(pair["config"]["relationship"],"same_source");self.assertEqual(len(pair["pair_sample"]),3)
        self.assertEqual(pair["metrics"]["uniform"]["relative_count"],2);self.assertEqual(a["artifact_sha256"],{k:_hash(r[k]) for k in ("allocation_json","paired_json","source_geojson","target_geojson","observation_csv")})
        self.assertEqual(r,reopen_controlled(p,r["evidence_json"]))
        self.assertEqual(e["sha256"],_sha({k:v for k,v in e.items() if k!="sha256"}))
    def test_official_coarse_never_drives_model(self):
        p=args();a=run_controlled(**p)
        p["reconciliation"]["coarse_raw"]=make(b"id;x;y;count\nc1;4321100;3210100;800\nc2;4321300;3210100;1000\n",scope=None)
        b=run_controlled(**p)
        self.assertEqual(a["allocation_json"],b["allocation_json"]);self.assertEqual(a["paired_json"],b["paired_json"])
        self.assertNotEqual(a["evidence_json"],b["evidence_json"])
        with self.assertRaisesRegex(ValueError,"differs"):reopen_controlled(p,a["evidence_json"])
    def test_negative_weight_missing_and_user_confirmation(self):
        for v in ("confirmed","not_fitted"):
            p=args();p["raster_config"][v]=False
            with self.assertRaisesRegex(ValueError,"Confirm"):run_controlled(**p)
        p=args();p["raster_base64"]=raster([[1,1,1,1],[1,-9999,2,1]],nodata=-9999)
        with self.assertRaisesRegex(ValueError,"NoData"):run_controlled(**p)
    def test_weight_changes_stale_and_pair_upload_rejected(self):
        p=args();r=run_controlled(**p);p["raster_config"]["metadata_reference"]="changed metadata"
        with self.assertRaisesRegex(ValueError,"differs"):reopen_controlled(p,r["evidence_json"])
        p=args();p["raster_base64"]=raster()
        with self.assertRaisesRegex(ValueError,"differs"):reopen_controlled(p,r["evidence_json"])
        p=args();p["reconciliation"]["paired_evidence"]="{}"
        with self.assertRaisesRegex(ValueError,"not accepted"):run_controlled(**p)

    def test_formula_like_id_refused_before_raw_csv_export(self):
        from test_grid_cross_scale import D,C
        from generic_grid_support import reconstruct_grid
        from generic_grid_allocation_workflow import grid_binding
        p=args();r=p["reconciliation"];r["fine_raw"]=make(D.replace(b"001;",b"=1+1;"));r["fine_binding"]=grid_binding(reconstruct_grid(r["fine_raw"],C))
        with self.assertRaisesRegex(ValueError,"Formula-like"):run_controlled(**p)
