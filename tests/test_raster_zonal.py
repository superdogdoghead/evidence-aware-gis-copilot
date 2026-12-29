import base64
import csv
import io
import json
import unittest
import numpy as np
from rasterio import Env
from rasterio.io import MemoryFile
from rasterio.transform import from_origin, Affine
from generic_raster_zonal import analyze_zones, demo, export_zones, preflight, reopen_zones

def make_raster(data,*,crs="EPSG:3035",transform=from_origin(4321000,3210200,100,100),nodata=None,mask=None,scale=1):
    a=np.asarray(data)
    with Env(GDAL_TIFF_INTERNAL_MASK=True):
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",width=a.shape[1],height=a.shape[0],count=1,dtype=a.dtype,crs=crs,transform=transform,nodata=nodata) as ds:
                ds.write(a,1);ds.scales=(scale,)
                if mask is not None:ds.write_mask(np.asarray(mask,dtype="uint8"))
            return base64.b64encode(mem.read()).decode("ascii")

class RasterZonalTests(unittest.TestCase):
    def assert_close(self,a,b):self.assertAlmostEqual(a,b,places=7)

    def test_preflight_embedded_crs_nodata(self):
        p=demo();m=preflight(p["raster_base64"])
        self.assertEqual((m["width"],m["height"],m["band_count"]),(3,2,1))
        self.assertEqual(m["raster_crs"],"EPSG:3035")
        self.assertEqual(m["pixel_area_m2"],10000)
        self.assertEqual(m["bands"][0]["nodata"],-9999)
        self.assertTrue(m["bands"][0]["supported"])

    def test_intensity_exact_area_and_center_hand_count(self):
        r=analyze_zones(**demo());z=r["zones"][0]
        self.assertEqual(z["zone_area_m2"],20800)
        self.assertEqual(z["valid_area_m2"],16800)
        self.assertEqual(z["invalid_area_m2"],4000)
        self.assertEqual(z["outside_raster_m2"],0)
        self.assertEqual(z["invalid_reason_area_m2"]["nodata"],4000)
        self.assert_close(z["area_statistic"],(10*6400+20*6400+40*4000)/16800)
        self.assert_close(z["center_statistic"],70/3)
        self.assertEqual(z["coverage_status"],"partial_valid_coverage")
        self.assertEqual(z["center_valid_pixels"],3)
        self.assertEqual(len([c for c in r["cell_evidence"] if c["zone_key"]==z["zone_key"]]),4)

    def test_pixel_total_not_mean(self):
        p=demo();p["config"]["semantics"]="pixel_total"
        z=analyze_zones(**p)["zones"][0]
        self.assert_close(z["area_statistic"],35.2)
        self.assert_close(z["center_statistic"],70)
        p["raster_base64"]=make_raster(np.array([[-10,20,30],[40,50,60]],dtype="float32"))
        with self.assertRaisesRegex(ValueError,"nonnegative"):analyze_zones(**p)

    def test_category_share_and_invalid_float(self):
        p=demo();p["config"]["semantics"]="categorical"
        z=analyze_zones(**p)["zones"][0]
        self.assertIsNone(z["area_statistic"]);self.assertIsNone(z["center_statistic"])
        self.assertEqual([x["class_code"] for x in z["classes"]],[10,20,40])
        self.assert_close(z["classes"][0]["area_share_valid"],6400/16800)
        self.assert_close(sum(x["area_share_valid"] for x in z["classes"]),1)
        self.assert_close(sum(x["center_share_valid"] for x in z["classes"]),1)
        p["raster_base64"]=make_raster(np.array([[0.5,2,3],[4,5,6]],dtype="float32"))
        with self.assertRaisesRegex(ValueError,"integer class"):analyze_zones(**p)

    def test_nodata_and_outside_null(self):
        a,b,c=analyze_zones(**demo())["zones"]
        self.assertEqual(b["coverage_status"],"no_valid_data")
        self.assertEqual(b["raster_coverage_fraction"],1)
        self.assertEqual(b["valid_coverage_fraction"],0)
        self.assertIsNone(b["area_statistic"])
        self.assertEqual(c["coverage_status"],"no_raster_overlap")
        self.assertEqual(c["outside_raster_m2"],c["zone_area_m2"])
        self.assertIsNone(c["center_statistic"])

    def test_nonfinite_internal_mask_and_valid_zero_no_nodata(self):
        p=demo()
        p["raster_base64"]=make_raster(np.array([[0,np.nan,2],[5,7,9]],dtype="float32"),mask=[[255,255,255],[0,255,255]])
        z=analyze_zones(**p)["zones"][0]
        self.assertEqual(z["valid_intersecting_pixels"],2)
        self.assertEqual(z["invalid_reason_area_m2"]["nonfinite"],6400)
        self.assertEqual(z["invalid_reason_area_m2"]["mask_invalid"],4000)
        self.assert_close(z["area_statistic"],(0*6400+7*4000)/10400)

    def test_explicit_nodata_even_when_mask_marks_valid(self):
        p=demo();p["raster_base64"]=make_raster(np.array([[0,2,3],[4,5,6]],dtype="int16"),nodata=0,mask=[[255]*3,[255]*3])
        z=analyze_zones(**p)["zones"][0]
        self.assertEqual(z["invalid_reason_area_m2"]["nodata"],6400)
        self.assertEqual(z["valid_intersecting_pixels"],3)

    def test_no_center_valid_but_fractional_support(self):
        p=demo();d=json.loads(p["zone_raw"]);d["features"]=d["features"][:1]
        x,y=4321000,3210200
        d["features"][0]["geometry"]["coordinates"]=[[[x,y],[x+10,y],[x+10,y-10],[x,y-10],[x,y]]]
        p["zone_raw"]=json.dumps(d);z=analyze_zones(**p)["zones"][0]
        self.assertEqual(z["area_statistic"],10)
        self.assertIsNone(z["center_statistic"])
        self.assertEqual(z["valid_coverage_fraction"],1)

    def test_gate_crs_missing_rotated_nonmetre_and_band(self):
        data=np.ones((2,3),dtype="float32")
        for kwargs in ({"crs":None},{"crs":"EPSG:4326"},{"transform":Affine(100,1,4321000,0,-100,3210200)}):
            with self.assertRaises(ValueError):preflight(make_raster(data,**kwargs))
        p=demo();p["config"]["band"]=True
        with self.assertRaisesRegex(ValueError,"band"):analyze_zones(**p)
        p=demo();p["config"]["raster_crs"]="EPSG:3857"
        with self.assertRaisesRegex(ValueError,"conflicts"):analyze_zones(**p)
        p=demo();p["raster_base64"]=make_raster(data,scale=2)
        with self.assertRaisesRegex(ValueError,"scale"):analyze_zones(**p)

    def test_zone_reprojection_explicit_native_raster(self):
        from pyproj import Transformer
        from shapely.geometry import shape, mapping
        from shapely.ops import transform
        p=demo();native=analyze_zones(**p)["zones"][0]
        doc=json.loads(p["zone_raw"]);doc["crs"]["properties"]["name"]="EPSG:4326"
        to_lonlat=Transformer.from_crs("EPSG:3035","EPSG:4326",always_xy=True).transform
        for feat in doc["features"]:feat["geometry"]=mapping(transform(to_lonlat,shape(feat["geometry"])))
        p["zone_raw"]=json.dumps(doc);p["config"]["zone_crs"]="EPSG:4326"
        r=analyze_zones(**p);z=r["zones"][0]
        self.assertAlmostEqual(z["area_statistic"],native["area_statistic"],places=5)
        self.assertAlmostEqual(z["valid_coverage_fraction"],native["valid_coverage_fraction"],places=5)
        self.assertEqual(r["metadata"]["raster_crs"],"EPSG:3035")
        p["config"]["zone_crs"]="EPSG:3857"
        with self.assertRaisesRegex(ValueError,"conflicts"):analyze_zones(**p)

    def test_invalid_raster_unconfirmed_duplicate_zone(self):
        with self.assertRaises(ValueError):preflight(base64.b64encode(b"<VRTDataset/>").decode())
        p=demo();p["config"]["confirmed"]=False
        with self.assertRaises(ValueError):analyze_zones(**p)
        p=demo();d=json.loads(p["zone_raw"]);d["features"][1]["id"]=d["features"][0]["id"];p["zone_raw"]=json.dumps(d)
        with self.assertRaisesRegex(ValueError,"duplicate zone"):analyze_zones(**p)

    def test_export_reopen_raw_config_tamper(self):
        p=demo();r=analyze_zones(**p);d=export_zones(r)
        self.assertEqual(d,reopen_zones(p,d["evidence_json"]))
        geo=json.loads(d["zone_geojson"])
        self.assertIsNone(geo["features"][1]["properties"]["area_statistic"])
        rows=list(csv.DictReader(io.StringIO(d["csv"])))
        self.assertEqual(len(rows),len(r["zones"])+len(r["cell_evidence"]))
        self.assertTrue(all(x["audit_sha256"]==r["sha256"] for x in rows))
        changed={**p,"zone_raw":p["zone_raw"]+" "}
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_zones(changed,d["evidence_json"])
        changed={**p,"config":{**p["config"],"unit":"changed"}}
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_zones(changed,d["evidence_json"])
        r["zones"][0]["area_statistic"]=999
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):reopen_zones(p,json.dumps(r))

    def test_raster_identity_not_filename_and_partial_coverage(self):
        p=demo();r=analyze_zones(**p)
        changed={**p,"raster_base64":make_raster(np.array([[10,20,30],[40,-9999,60]],dtype="float32"),nodata=-9999)}
        # The independently encoded TIFF may have matching content bytes; changing actual data cannot match.
        changed["raster_base64"]=make_raster(np.array([[11,20,30],[40,-9999,60]],dtype="float32"),nodata=-9999)
        with self.assertRaisesRegex(ValueError,"does not match"):reopen_zones(changed,export_zones(r)["evidence_json"])
