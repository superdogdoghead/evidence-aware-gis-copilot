import json
import unittest
from copy import deepcopy
from hashlib import sha256
from project_workbench import profile_source, seal_manifest, reopen_manifest, open_manifest_text, MAX_SOURCE
from generic_foundation import digest

def geo(kind="Point", coords=None):
    if coords is None: coords=[1,2] if kind=="Point" else [[[0,0],[1,0],[1,1],[0,0]]]
    return json.dumps({"type":"FeatureCollection","features":[{"type":"Feature","id":"p","properties":{"private":"DO_NOT_EXPORT"},"geometry":{"type":kind,"coordinates":coords}}]})

class TestProjectWorkbench(unittest.TestCase):
    def setUp(self):
        self.p=profile_source(dict(name="points.geojson",text=geo()))
        self.a=profile_source(dict(name="area.geojson",text=geo("Polygon")))
        self.body=dict(schema="gis-workbench/1",project_id="a"*32,title="Test",sources=[self.p,self.a],runs=[])
    def test_exact_fingerprint_and_no_raw(self):
        self.assertEqual(self.p["sha256"],sha256(geo().encode()).hexdigest())
        self.assertEqual((self.p["role"],self.a["role"]),("point","polygon"))
        self.assertEqual(self.a["layer"],"Features")
        self.assertEqual(self.p["crs_source"],"geojson_wgs84_default")
        self.assertNotIn("DO_NOT_EXPORT",json.dumps(seal_manifest(self.body)))
        self.assertNotEqual(profile_source(dict(name="points.geojson",text=geo()+" "))["sha256"],self.p["sha256"])
    def test_invalid_source_bounds(self):
        for name,text in [("../outside.geojson",geo()),("C:\\private.geojson",geo()),("empty.geojson",""),("large.geojson"," "*(MAX_SOURCE+1)),("line.geojson",geo("LineString",[[0,0],[1,1]])),("empty.geojson",'{"type":"FeatureCollection","features":[]}'),("wrong.geojson",geo("Point",[900,900]))]:
            with self.subTest(name=name),self.assertRaises(ValueError): profile_source(dict(name=name,text=text))
    def test_manifest_tamper_and_unknown_keys(self):
        s=seal_manifest(self.body);self.assertEqual(reopen_manifest(s),s)
        self.assertEqual(open_manifest_text({"text":json.dumps(s)}),s)
        with self.assertRaises(ValueError):open_manifest_text({"text":json.dumps(s).replace("\"title\":","\"title\":\"duplicate\",\"title\":",1)})
        with self.assertRaises(ValueError): reopen_manifest({**s,"title":"Changed"})
        with self.assertRaises(ValueError): seal_manifest({**self.body,"raw_coordinates":[]})
        bad=deepcopy(self.body);bad["sources"][0]["geometry"]={"secret":True}
        with self.assertRaises(ValueError): seal_manifest(bad)
    def test_record_lineage(self):
        run=dict(task="point",sources=[self.p["sha256"],self.a["sha256"]],result_sha256="b"*64,method_sha256="c"*64,counts=dict(points=1,eligible=1,review=0,unmatched=0,invalid=0))
        self.body["runs"]=[run];self.assertEqual(reopen_manifest(seal_manifest(self.body))["runs"],[run])
        self.body["sources"].pop();self.assertEqual(seal_manifest(self.body)["runs"],[run]) # historical reference
        with self.assertRaises(ValueError):seal_manifest({**self.body,"runs":[{**run,"sources":list(reversed(run["sources"]))}]})
        with self.assertRaises(ValueError):seal_manifest({**self.body,"runs":[{**run,"counts":{**run["counts"],"points":2}}]})
    def test_duplicate_and_limits(self):
        for replacement in [[self.p,self.p],[{**self.p,"size":MAX_SOURCE+1}],[{**self.p,"valid":0}]]:
            with self.assertRaises(ValueError):seal_manifest({**self.body,"sources":replacement})

if __name__=="__main__":unittest.main()
