import copy
import hashlib
import json
import unittest
from shapely.geometry import shape
from generic_grid_support import reconstruct_grid
from generic_area_allocation import allocate_area
from generic_point_review import _sha

def make(xy,ids=None):
    f=[{"type":"Feature","id":ids[i] if ids else str(i),"geometry":{"type":"Point","coordinates":p},"properties":{"population":100+i,"unknown":None}} for i,p in enumerate(xy)]
    return {"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3035"}},"features":f}

CONFIG={"crs":"EPSG:3035","size_m":100,"origin_x":0,"origin_y":0,"position":"center","metadata_reference":"Synthetic documented lattice","confirmed":True}
def run(doc,**kwargs): return reconstruct_grid(json.dumps(doc),{**CONFIG,**kwargs})

class GridSupportTests(unittest.TestCase):
    def setUp(self):
        self.doc=make([[4321050,3210050],[4321150,3210050]])
    def test_support_geometry_exact_properties_fingerprints_and_adjacency(self):
        raw=json.dumps(self.doc)
        r=reconstruct_grid(raw,CONFIG); geo=json.loads(r["support_json"]);ev=r["evidence"]
        self.assertEqual(ev["source_raw_sha256"],hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(ev["support_canonical_sha256"],_sha(geo))
        digest=ev["sha256"];self.assertEqual(digest,_sha({k:v for k,v in ev.items() if k!="sha256"}))
        a,b=[shape(f["geometry"]) for f in geo["features"]]
        self.assertEqual(a.bounds,(4321000,3210000,4321100,3210100));self.assertEqual(b.bounds,(4321100,3210000,4321200,3210100))
        self.assertEqual(a.area,10000);self.assertEqual(a.intersection(b).area,0);self.assertTrue(a.touches(b))
        self.assertEqual([f["properties"] for f in geo["features"]],[f["properties"] for f in self.doc["features"]])
        self.assertEqual([f["id"] for f in geo["features"]],["0","1"])
        self.assertEqual(r,reconstruct_grid(raw,CONFIG))
    def test_lower_left_and_shifted_origin(self):
        doc=make([[4321007,3210009],[4320907,3210009]])
        r=run(doc,position="lower_left",origin_x=4321007,origin_y=3210009)
        self.assertEqual([x["grid_column"] for x in r["evidence"]["rows"]],[0,-1])
        self.assertEqual(r["evidence"]["rows"][0]["native_bounds_xy"],[4321007,3210009,4321107,3210109])
    def test_reject_off_grid_and_duplicate_cells_ids(self):
        for doc,reason in [(make([[4321050.1,3210050]]),"off documented"),(make([[4321050,3210050],[4321050,3210050]]),"duplicate grid"),(make([[4321050,3210050],[4321150,3210050]],["x","x"]),"duplicate source ID")]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError,reason):run(doc)
    def test_reject_rounded_submicrometre(self):
        raw=json.dumps(self.doc).replace("4321050,", "4321050.00000000001,",1)
        with self.assertRaisesRegex(ValueError,"six decimal"):reconstruct_grid(raw,CONFIG)
    def test_fail_closed_config_and_crs(self):
        for kw in [{"confirmed":False},{"crs":""},{"crs":"EPSG:3857"},{"size_m":0},{"position":"unknown"},{"metadata_reference":""}]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):run(self.doc,**kw)
        doc=copy.deepcopy(self.doc);doc.pop("crs")
        for crs in ["EPSG:4326","EPSG:2263"]:
            with self.assertRaisesRegex(ValueError,"metres"):run(doc,crs=crs)
    def test_reject_invalid_geometry_or_unsafe_id(self):
        for update in [{"geometry":{"type":"Point","coordinates":[4321050,3210050,1]}},{"geometry":None},{"id":2**54},{"properties":[]}]:
            doc=copy.deepcopy(self.doc);doc["features"][0].update(update)
            with self.assertRaises(ValueError):run(doc)
    def test_actual_area_allocation_roundtrip(self):
        support=json.loads(run(self.doc)["support_json"])
        target={"type":"FeatureCollection","crs":support["crs"],"features":[support["features"][0]]}
        r=allocate_area(support,target,field="population",semantics="additive_total")
        self.assertAlmostEqual(r["sources"][0]["allocated"],100,places=7)
        self.assertAlmostEqual(r["sources"][1]["residual"],101,places=7)
        self.assertAlmostEqual(r["targets"][0]["allocated"],100,places=7)
    def test_text_metadata_preserves_declared_precision(self):
        self.assertEqual(run(self.doc, size_m="100", origin_x="0", origin_y="0")["evidence"]["cell_count"], 2)
        with self.assertRaisesRegex(ValueError,"six fractional"):
            run(self.doc, origin_x="0.000000000000000001")
    def test_duplicate_json_key(self):
        raw=json.dumps(self.doc).replace('"population": 100','"population": 90, "population": 100',1)
        with self.assertRaisesRegex(ValueError,"Duplicate JSON"):reconstruct_grid(raw,CONFIG)
