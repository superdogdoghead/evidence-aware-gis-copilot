import json
import unittest
from unittest.mock import patch
from generic_guided_preflight import guided_point_preflight


def fc(*features, **meta): return {"type":"FeatureCollection", "features":list(features), **meta}
def feature(g, props=None, id=None):
    row = {"type":"Feature", "geometry":g, "properties":props or {}}
    if id is not None: row["id"]=id
    return row

def pt(x=3,y=45,props=None,id=None):return feature({"type":"Point","coordinates":[x,y]},props,id)
def poly(x=3,y=45):return feature({"type":"Polygon","coordinates":[[[x,y],[x+.01,y],[x+.01,y+.01],[x,y+.01],[x,y]]]})
def run(a,b):return guided_point_preflight({"files":[json.dumps(a),json.dumps(b)]})

class GuidedPreflightTests(unittest.TestCase):
    def test_reversed_and_metadata_only(self):
        a=fc(pt(props={"zensus_GRID":"private-value", "population":101},id="private-id"),pt(props={"population":None}),feature(None))
        b=fc(poly())
        result=run(b,a)
        self.assertEqual(result["roles"],{"polygon":0,"point":1})
        q=result["files"][1]
        self.assertEqual(q["geometry_types"],{"Point":2,"null":1});self.assertEqual(q["valid_count"],2);self.assertEqual(q["invalid_count"],1)
        self.assertEqual(q["invalid_reasons"],{"empty_geometry":1});self.assertEqual(q["field_counts"],{"population":2,"zensus_GRID":1})
        self.assertTrue(result["semantic_confirmation_required"]);self.assertNotIn("point_semantics",result)
        raw=json.dumps(result);self.assertNotIn("private-value",raw);self.assertNotIn("private-id",raw);self.assertNotIn("coordinates",raw)
        self.assertEqual(q["crs_source"],"geojson_wgs84_default")
    def test_geometry_ambiguity_and_missing_features(self):
        for a,b in [(fc(pt(),poly()),fc(poly())),(fc(feature(None)),fc(poly())),(fc(),fc(poly())),(fc(pt()),fc(pt())),(fc(feature({"type":"MultiPoint","coordinates":[[3,45]]})),fc(poly())),(fc({"type":"Feature"}),fc(poly())),(fc(pt(),feature({"coordinates":[3,45]})),fc(poly()))]:
            with self.subTest(a=a):
                with self.assertRaises(ValueError):run(a,b)
    def test_crs_explicit_and_no_guess(self):
        crs={"type":"name","properties":{"name":"EPSG:32631"}}
        result=run(fc(pt(500000,4980000),crs=crs),fc(poly(500000,4980000),crs=crs))
        self.assertEqual(result["files"][0]["crs"],"EPSG:32631");self.assertEqual(result["files"][0]["crs_source"],"legacy_declaration")
        for a in (fc(pt(500000,4980000)),fc(pt(),crs=None),fc(pt(),crs={"type":"name","properties":{"name":"bogus"}})):
            with self.assertRaisesRegex(ValueError,"CRS"):run(a,fc(poly()))
    def test_duplicate_and_invalid_counts(self):
        result=run(fc(pt(id="same"),pt(id="same"),feature({"type":"Point","coordinates":[]})),fc(poly()))
        q=result["files"][0];self.assertEqual(q["duplicate_id_rows"],2);self.assertEqual(q["duplicate_geometry_rows"],2);self.assertEqual(q["invalid_count"],1)
    def test_bounded_fields_and_strict_raw_json(self):
        a=fc(pt(props={**{f"field{k}":k for k in range(25)},"a"*300:1,"bad\nname":2}))
        result=run(a,fc(poly()));q=result["files"][0];self.assertEqual(len(q["field_counts"]),20);self.assertEqual(q["field_count_total"],27);self.assertTrue(q["field_counts_truncated"])
        b=json.dumps(fc(poly()))
        for bad in ('{"type":"FeatureCollection","type":"FeatureCollection","features":[]}', '\ufeff'+json.dumps(a),'{"type":"FeatureCollection","features":[NaN]}','{"type":"FeatureCollection","features":[1e999]}','not JSON'):
            with self.assertRaises(ValueError):guided_point_preflight({"files":[bad,b]})
        with patch('generic_guided_preflight.MAX_FILE_BYTES',30):
            with self.assertRaisesRegex(ValueError,"16 MiB"):run(a,fc(poly()))
        with patch('generic_point_review.MAX_FEATURES',1):
            with self.assertRaises(ValueError):run(fc(pt(),pt()),fc(poly()))
    def test_browser_numeric_id_precision_guard(self):
        result=run(fc(pt(id=1), pt(id=1.0)),fc(poly()))
        self.assertEqual(result["files"][0]["duplicate_id_rows"],2)
        for identifier in (2**53, -(2**53), float(2**53)):
            with self.assertRaisesRegex(ValueError,"convert source feature IDs to text"):
                run(fc(pt(id=identifier)),fc(poly()))
        result=run(fc(pt(id=str(2**53)),pt(id=str(2**53+1))),fc(poly()))
        self.assertEqual(result["files"][0]["duplicate_id_rows"],0)

    def test_mixed_polygon_multipolygon_known(self):
        f=poly();multi=feature({"type":"MultiPolygon","coordinates":[f["geometry"]["coordinates"]]})
        result=run(fc(pt()),fc(f,multi));self.assertEqual(result["files"][1]["geometry_types"],{"MultiPolygon":1,"Polygon":1})

if __name__ == '__main__':unittest.main()
