import csv
import io
import json
import math
import unittest
from pyproj import CRS as PyCRS, Transformer
from shapely.geometry import box, Polygon, mapping, shape
from shapely import transform
from generic_area_allocation import allocate_area, export_area_csv

X, Y = 500000, 5000000
CRS = "EPSG:32631"


def fc(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def feat(geom, id=None, props=None):
    obj = {"type": "Feature", "geometry": mapping(geom) if geom is not None else None,
           "properties": props if props is not None else {}}
    if id is not None:
        obj["id"] = id
    return obj


def poly(x1, y1, x2, y2, id=None, props=None):
    return feat(box(X+x1,Y+y1,X+x2,Y+y2), id, props)


def audit(s, t, **kw):
    return allocate_area(s, t, kw.pop("source_crs", CRS), kw.pop("target_crs", CRS),
                         kw.pop("field", "total"), kw.pop("semantics", "additive_total"), **kw)


class AreaAllocationTest(unittest.TestCase):
    def test_partial_coverage_zero_uncovered_and_no_renormalization(self):
        s = fc(poly(0,0,100,100,"S1",{"total": 100}), poly(200,0,300,100,"S2",{"total": 0}),
               poly(400,0,500,100,"S3",{"total": 50}))
        t = fc(poly(0,0,50,100,"T1"), poly(50,0,75,100,"T2"),
               poly(200,0,300,100,"T3"), poly(600,0,700,100,"T4"))
        r = audit(s,t)
        self.assertEqual(len(r["edges"]),3)
        self.assertAlmostEqual(r["sources"][0]["allocated"],75,delta=.005)
        self.assertAlmostEqual(r["sources"][0]["residual"],25,delta=.005)
        self.assertAlmostEqual(r["sources"][0]["coverage_fraction"],.75,delta=.00005)
        self.assertEqual(r["sources"][1]["allocated"],0)
        self.assertEqual(r["sources"][1]["residual"],0)
        self.assertEqual(r["sources"][1]["coverage_status"],"full")
        self.assertEqual(r["sources"][2]["residual"],50)
        self.assertEqual(r["sources"][2]["coverage_status"],"uncovered")
        self.assertEqual(r["targets"][3]["edge_count"],0)
        self.assertEqual(r["totals"]["source_total"],150)
        self.assertAlmostEqual(r["totals"]["allocated_total"],75,delta=.005)
        self.assertAlmostEqual(r["totals"]["residual_total"],75,delta=.005)
        self.assertLessEqual(abs(r["totals"]["conservation_error"]),r["totals"]["tolerance"])
        self.assertEqual(r["counts"]["zero_value_sources"],1)
        self.assertEqual(r["counts"]["source_uncovered"],1)
        self.assertEqual(r["counts"]["target_uncovered"],1)
        self.assertEqual(r["sha256"],audit(s,t)["sha256"])
        json.dumps(r,allow_nan=False)

    def test_independent_projected_geometry_closure(self):
        s = fc(poly(0,0,100,100,"S",{"total": 120}))
        t = fc(poly(20,20,50,50,"a"), poly(70,70,100,100,"b"))
        r = audit(s,t)
        # Independent brute-force intersection using explicit pyproj transformation from
        # original coordinates into the advertised LAEA. No STRtree/result geometry use.
        tr = Transformer.from_crs(CRS, PyCRS.from_user_input(r["metadata"]["area_crs"]),always_xy=True)
        convert = lambda g: transform(g,tr.transform,interleaved=False)
        source = convert(shape(s["features"][0]["geometry"]))
        expected = [source.intersection(convert(shape(f["geometry"]))).area/source.area for f in t["features"]]
        for edge,weight in zip(r["edges"],expected):
            self.assertAlmostEqual(edge["weight"],weight,delta=1e-8)
            self.assertAlmostEqual(edge["allocation"],weight*120,delta=1e-6)
        self.assertEqual(r["sources"][0]["target_keys"],[row["target_key"] for row in r["targets"]])
        self.assertTrue(all(row["source_keys"] == [r["sources"][0]["source_key"]] for row in r["targets"]))
        self.assertEqual(r["sources"][0]["source_geometry"], s["features"][0]["geometry"])

    def test_source_overlap_rejected_and_target_overlap_inside_rejected(self):
        sources_overlap=fc(poly(0,0,100,100,"A",{"total":1}),poly(50,0,150,100,"B",{"total":2}))
        with self.assertRaisesRegex(ValueError,"Positive-area source overlap.*source-000001.*source-000002"):
            audit(sources_overlap,fc())
        s=fc(poly(0,0,100,100,"S",{"total":100}))
        t=fc(poly(0,0,80,100,"A"),poly(50,0,120,100,"B"))
        with self.assertRaisesRegex(ValueError,"Positive-area target overlap within source-000001.*target-000001.*target-000002"):
            audit(s,t)

    def test_target_overlap_outside_source_warns_without_blocking(self):
        s=fc(poly(0,0,100,100,"S",{"total":100}))
        t=fc(poly(0,0,100,100,"T"),poly(200,0,300,100,"A"),poly(250,0,350,100,"B"))
        r=audit(s,t)
        # Cross-platform LAEA overlay can differ by a few ULP (Linux observed
        # 100.00000000000003). Use the engine's declared conservation tolerance,
        # without altering positive-overlap rules or the result itself.
        self.assertAlmostEqual(r["totals"]["allocated_total"],100,delta=r["totals"]["tolerance"])
        self.assertAlmostEqual(r["totals"]["residual_total"],0,delta=r["totals"]["tolerance"])
        self.assertLessEqual(abs(r["totals"]["conservation_error"]),r["totals"]["tolerance"])
        self.assertEqual(r["counts"]["outside_source_target_overlap_pairs"],1)
        self.assertEqual(r["counts"]["target_uncovered"],2)
        self.assertEqual(r["outside_source_target_overlaps"][0]["target_key_a"],"target-000002")
        self.assertTrue(any("outside all source" in w for w in r["warnings"]))

    def test_boundary_only_not_allocated_and_empty_targets_preserve_residual(self):
        s=fc(poly(0,0,100,100,"S",{"total":10}))
        t=fc(poly(100,0,200,100,"edge"))
        r=audit(s,t)
        self.assertEqual(r["counts"]["boundary_only_pairs"],1)
        self.assertEqual(r["edges"],[])
        self.assertEqual(r["totals"]["allocated_total"],0)
        self.assertEqual(r["totals"]["residual_total"],10)
        r=audit(s,fc())
        self.assertEqual(r["sources"][0]["residual"],10)
        self.assertEqual(r["counts"]["source_uncovered"],1)

    def test_mixed_crs_and_source_hole(self):
        shell=[(X,Y),(X+100,Y),(X+100,Y+100),(X,Y+100),(X,Y)]
        hole=[(X+20,Y+20),(X+80,Y+20),(X+80,Y+80),(X+20,Y+80),(X+20,Y+20)]
        polygon=Polygon(shell,[hole]); s=fc(feat(polygon,"source",{"total":80}))
        tr=Transformer.from_crs(CRS,"EPSG:4326",always_xy=True)
        geographic=transform(polygon,tr.transform,interleaved=False)
        r=audit(s,fc(feat(geographic,"target")),target_crs=None)
        self.assertAlmostEqual(r["totals"]["allocated_total"],80,places=10)
        self.assertEqual(r["metadata"]["target_crs_origin"],"geojson_wgs84_default")
        hole_target = fc(poly(30,30,70,70,"hole"))
        self.assertEqual(audit(s,hole_target)["edges"],[])

    def test_invalid_missing_negative_boolean_nonadditive_and_duplicate_fail(self):
        t=fc(poly(0,0,100,100,"T"))
        for value in (None, -1, True, "1", 2**53+1):
            with self.assertRaises(ValueError):
                audit(fc(poly(0,0,100,100,"S",{"total":value})),t)
        with self.assertRaisesRegex(ValueError,"Missing additive-total field"):
            audit(fc(poly(0,0,100,100,"S",{})),t)
        with self.assertRaisesRegex(ValueError,"additive_total semantics"):
            audit(fc(poly(0,0,100,100,"S",{"total":1})),t,semantics="percentage")
        with self.assertRaisesRegex(ValueError,"Duplicate source ID"):
            audit(fc(poly(0,0,100,100,"S",{"total":1}),poly(200,0,300,100,"S",{"total":2})),t)
        with self.assertRaisesRegex(ValueError,"Duplicate target ID"):
            audit(fc(poly(0,0,100,100,"S",{"total":1})),fc(poly(0,0,100,100,"T"),poly(200,0,300,100,"T")))
        malformed={"type":"Feature","geometry":{"type":"Polygon","coordinates":[[[X,Y],[X+1,Y],[X+1,Y+1],[X,Y+1]]]},"properties":{"total":1}}
        with self.assertRaisesRegex(ValueError,"Invalid source geometry.*invalid_polygon_rings"):
            audit(fc(malformed),t)
        with self.assertRaisesRegex(ValueError,"Invalid target geometry"):
            audit(fc(poly(0,0,100,100,"S",{"total":1})),fc(feat(None,"bad")))
        with self.assertRaisesRegex(ValueError,"150 km"):
            audit(fc(feat(box(0,0,1,1),props={"total":1})),fc(feat(box(5,0,6,1))),source_crs=None,target_crs=None)

    def test_csv_closure_uncovered_formula_safety_and_hash_seal(self):
        s=fc(poly(0,0,100,100,"=unsafe",{"total":100}),poly(200,0,300,100,"S2",{"total":5}))
        t=fc(poly(0,0,100,100,"@unsafe"),poly(400,0,500,100,"T2"))
        r=audit(s,t)
        records=list(csv.DictReader(io.StringIO(export_area_csv(r))))
        self.assertEqual([row["row_type"] for row in records],["edge","source_uncovered","target_uncovered"])
        self.assertEqual(records[0]["source_id"],"'=unsafe")
        self.assertEqual(records[0]["target_id"],"'@unsafe")
        self.assertEqual(r["sources"][0]["source_id"],"=unsafe")
        self.assertEqual({row["source_key"] for row in records if row["source_key"]},{row["source_key"] for row in r["sources"]})
        self.assertEqual({row["target_key"] for row in records if row["target_key"]},{row["target_key"] for row in r["targets"]})
        r["totals"]["source_total"]=999
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            export_area_csv(r)


    def test_multiple_source_supports_one_target_no_duplicate_mass(self):
        source = fc(poly(0,0,100,100,"S1",{"total":100}), poly(100,0,200,100,"S2",{"total":200}))
        target = fc(poly(50,0,150,100,"crosses source boundary"))
        r = audit(source,target)
        self.assertEqual(len(r["edges"]),2)
        self.assertEqual(r["targets"][0]["source_keys"],[row["source_key"] for row in r["sources"]])
        self.assertAlmostEqual(r["targets"][0]["allocated"],150,delta=.005)
        self.assertAlmostEqual(r["totals"]["residual_total"],150,delta=.005)
        self.assertAlmostEqual(r["targets"][0]["coverage_fraction"],1,delta=.00005)
        self.assertLessEqual(abs(r["totals"]["conservation_error"]),r["totals"]["tolerance"])

if __name__ == "__main__":
    unittest.main()
