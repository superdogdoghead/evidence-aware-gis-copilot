from pathlib import Path
import math
import unittest
import json
import base64
import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import box,mapping
from generic_raster_weighted import compare_raster,demo,reopen_raster
from generic_ancillary_area import export_comparison
from generic_paired_method_validation import compare_paired
from generic_point_review import _json

def raster(values,*,nodata=None,mask=None):
    a=np.array([values],dtype="float32")
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",width=len(values),height=1,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(4321000,3210200,100,100),nodata=nodata) as ds:
            ds.write(a,1)
            if mask is not None:ds.write_mask(np.array([mask],dtype="uint8"))
        return base64.b64encode(mem.read()).decode("ascii")

class RasterWeighted(unittest.TestCase):
    def test_exact_demo(self):
        p=demo();r=compare_raster(**p);t=r["totals"]
        self.assertEqual((t["source_total"],t["uniform_allocated"],t["uniform_residual"],t["ancillary_allocated"],t["ancillary_residual"]),(120,80,40,60,60))
        self.assertEqual([(t["uniform_estimate"],t["ancillary_estimate"]) for t in r["targets"]],[(40,15),(40,45),(None,None)])
        self.assertEqual([x["pixel_value"] for x in r["source_pixel_fragments"]],[1,3,4])
        out=export_comparison(r);self.assertEqual(out,reopen_raster(p,out["evidence_json"]))
        geo=json.loads(out["target_geojson"]);self.assertIsNone(geo["features"][-1]["properties"]["ancillary_estimate"])
    def test_pixel_total_half_pixel(self):
        p=demo();p["config"]["weight_mode"]="pixel_total"
        target=json.loads(p["target_raw"]);target["features"][0]["geometry"]=mapping(box(4321000,3210100,4321050,3210200));p["target_raw"]=_json(target)
        r=compare_raster(**p)
        self.assertAlmostEqual(r["targets"][0]["ancillary_estimate"],7.5)
        self.assertAlmostEqual(r["targets"][0]["uniform_estimate"],20)
        self.assertAlmostEqual(r["totals"]["ancillary_residual"],67.5)
    def test_missing_and_outside_and_negative(self):
        for values,nodata,mask,reason in [([1,-9999,4],-9999,None,"NoData"),([1,3],None,None,"outside valid raster coverage"),
                   ([1,-3,4],None,None,"nonnegative"),([1,3,4],None,[255,0,255],"masked")]:
            with self.subTest(values=values,mask=mask):
                p=demo();p["raster_base64"]=raster(values,nodata=nodata,mask=mask)
                with self.assertRaisesRegex(ValueError,reason):compare_raster(**p)
    def test_zero_and_no_support(self):
        p=demo();p["raster_base64"]=raster([0,3,4]);r=compare_raster(**p)
        self.assertEqual(r["targets"][0]["ancillary_estimate"],0.0);self.assertIsNone(r["targets"][2]["ancillary_estimate"])
        p["raster_base64"]=raster([0,0,0])
        with self.assertRaisesRegex(ValueError,"Zero raster weight"):compare_raster(**p)
        src=json.loads(p["source_raw"]);src["features"][0]["properties"]["people"]=0;p["source_raw"]=_json(src)
        r=compare_raster(**p);self.assertEqual(r["targets"][0]["ancillary_estimate"],0);self.assertIsNone(r["targets"][2]["ancillary_estimate"])
    def test_crs_overlap_and_stale(self):
        p=demo();out=export_comparison(compare_raster(**p))
        p["config"]["weight_mode"]="pixel_total"
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_raster(p,out["evidence_json"])
        p=demo();p["config"]["raster_crs"]="EPSG:32618"
        with self.assertRaisesRegex(ValueError,"conflicts"):compare_raster(**p)
        p=demo();target=json.loads(p["target_raw"]);target["crs"]["properties"]["name"]="EPSG:32618";p["target_raw"]=_json(target);p["config"]["target_crs"]="EPSG:32618"
        with self.assertRaisesRegex(ValueError,"same|native projected"):compare_raster(**p)
        p=demo();target=json.loads(p["target_raw"]);target["features"][1]["geometry"]=target["features"][0]["geometry"];p["target_raw"]=_json(target)
        with self.assertRaisesRegex(ValueError,"target overlap"):compare_raster(**p)
    def test_grid_chain_and_observation(self):
        from test_grid_allocation_workflow import inputs
        from generic_grid_allocation_workflow import run_workflow,reopen_workflow
        p=inputs(single=True)
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",width=2,height=1,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(4321000,3210100,50,100)) as ds:
                ds.write(np.array([[1,3]],dtype="float32"),1)
            p["ancillary_raw"]=base64.b64encode(mem.read()).decode("ascii")
        p["allocation_config"].update(method="raster",ancillary={"crs":"EPSG:3035","band":1,"weight_mode":"density","weight_unit":"relative density","metadata_reference":"Synthetic two pixels"})
        out=run_workflow(**p);r=out["result"];a=r["downstream_result"]
        self.assertEqual(a["totals"]["uniform_allocated"],50)
        self.assertEqual(a["totals"]["ancillary_allocated"],25)
        self.assertEqual(a["totals"]["ancillary_residual"],75)
        self.assertEqual(r["raster_raw_sha256"],a["metadata"]["raster_raw_sha256"])
        self.assertEqual(out,reopen_workflow(p,out["evidence_json"]))
        c={"id_kind":"feature_id","target_id_field":None,"observation_id_column":"id","observation_value_column":"observed",
            "estimate_unit":"people","observation_unit":"people","estimate_date":"2020","observation_date":"2020",
            "observation_reference":"Synthetic holdout","relationship":"same_source","minimum_coverage":1,"variant":"both","confirmed":True}
        pair=compare_paired("grid",p,r["sha256"],"id,observed\nT1,20\n",c)["result"]
        self.assertEqual(pair["counts"]["scored"],1);self.assertEqual(pair["metrics"]["auxiliary"]["mae"],5)
    def test_same_sample_validation(self):
        p=demo();r=compare_raster(**p)
        c={"id_kind":"feature_id","target_id_field":None,"observation_id_column":"id","observation_value_column":"observed",
            "estimate_unit":"people","observation_unit":"people","estimate_date":"2020","observation_date":"2020",
            "observation_reference":"Synthetic holdout","relationship":"same_source","minimum_coverage":1,"variant":"both","confirmed":True}
        pair=compare_paired("raster",p,r["sha256"],"id,observed\nT1,15\nT2,0\nOUT,20\n",c)["result"]
        self.assertEqual(pair["counts"]["scored"],2);self.assertEqual(pair["counts"]["no_source_support"],1)
        self.assertEqual(pair["metrics"]["auxiliary"]["mae"],22.5)
        self.assertEqual(pair["metrics"]["auxiliary"]["relative_count"],1)
if __name__=="__main__":unittest.main()
