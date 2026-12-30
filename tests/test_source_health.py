"""P13: reuse parser truth; don't guess CRS, stable IDs or units."""
import json
import unittest
from source_health import inspect_health
from project_workbench import profile_source

def fc(features, **extra):return {"type":"FeatureCollection","features":features,**extra}
def f(i,geom,props):return {"type":"Feature","id":i,"geometry":geom,"properties":props}
def poly(x=10,y=50):
    return {"type":"Polygon","coordinates":[[[x,y],[x+.01,y],[x+.01,y+.01],[x,y+.01],[x,y]]]}
def check(features,**extra):
    v={"name":"local.geojson","text":json.dumps(fc(features,**extra))}
    return inspect_health(v),v

class HealthTests(unittest.TestCase):
    def test_exact_manifest_and_partial_issues(self):
        rows=[f("a",poly(),{"id_code":"x","roof_m":4,"unknown":None}),
              f("a",poly(),{"id_code":"x","roof_m":None,"unknown":" "}),
              f(None,None,{"roof_m":11})]
        h,v=check(rows)
        self.assertEqual(h["source"],profile_source(v))
        self.assertEqual((h["valid"],h["invalid"]),(2,1))
        self.assertEqual(h["invalid_reasons"],{"empty_geometry":1})
        self.assertEqual(h["ids"]["duplicate_rows"],2)
        self.assertEqual(h["ids"]["missing"],1)
        self.assertEqual(h["duplicate_geometry"],2)
        self.assertEqual(h["crs_source"],"geojson_wgs84_default")
        self.assertEqual(h["bounds"],[10,50,10.01,50.01])
        fields={f["name"]:f for f in h["fields"]}
        self.assertEqual((fields["unknown"]["null"],fields["unknown"]["blank"],fields["unknown"]["absent"]),(1,1,1))
        self.assertEqual(fields["roof_m"]["unit_hint"],"m")
        self.assertEqual(fields["unknown"]["unit_hint"],None)
        self.assertEqual(h["missing_fields"],3)
        v["id_field"]="id_code";r=inspect_health(v)
        self.assertEqual(r["source"],h["source"])
        self.assertEqual(r["ids"]["duplicate_rows"],2)
        self.assertEqual(r["ids"]["missing"],1)
        self.assertNotIn("source_id",json.dumps(h))
    def test_null_crs_and_bad_coordinates_block(self):
        h,_=check([f(1,poly(),{})],crs=None)
        self.assertIsNone(h["source"]);self.assertIsNone(h["valid"])
        self.assertIn({"level":"block","code":"crs_unresolved"},h["issues"])
        h,_=check([f(1,poly(423000,5000000),{})])
        self.assertIsNone(h["source"]);self.assertEqual(h["valid"],0)
        self.assertIn({"level":"block","code":"invalid_geometry","count":1},h["issues"])
    def test_explicit_projected_and_unknown_unit(self):
        p={"type":"name","properties":{"name":"EPSG:32632"}}
        h,_=check([f(1,poly(500000,5500000),{"energy_furlong":3,"energy_kWh":2})],crs=p)
        self.assertEqual(h["valid"],1);self.assertEqual(h["crs_kind"],"projected")
        self.assertTrue(h["bounds"]);fields={a["name"]:a for a in h["fields"]}
        self.assertIsNone(fields["energy_furlong"]["unit_hint"])
        self.assertEqual(fields["energy_kWh"]["hint_dimension"],"energy")
    def test_mixed_and_malformed_block(self):
        h,_=check([f("1",poly(),{}),f("2",{"type":"Point","coordinates":[10,50]}, {})])
        self.assertIsNone(h["source"])
        with self.assertRaises(ValueError):inspect_health({"name":"invalid.geojson","text":"not JSON"})
        with self.assertRaises(ValueError):inspect_health({"name":"wrong.gpkg","text":"{}"})
