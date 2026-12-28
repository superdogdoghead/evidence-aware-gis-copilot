import csv
import io
import json
import unittest
from pyproj import Transformer
from shapely.geometry import Point, box, mapping
from generic_point_review import analyze_points, export_point_csv

X = 500000
Y = 5000000
CRS = "EPSG:32631"


def fc(*features, crs=None):
    obj = {"type": "FeatureCollection", "features": list(features)}
    if crs is not None:
        obj["crs"] = {"type": "name", "properties": {"name": crs}}
    return obj


def feat(geom, id=None, props=None):
    obj = {"type": "Feature", "geometry": mapping(geom) if geom is not None else None,
           "properties": props if props is not None else {}}
    if id is not None:
        obj["id"] = id
    return obj


def pt(x, y, id=None, props=None):
    return feat(Point(X + x, Y + y), id, props)


def poly(x1, y1, x2, y2, id=None):
    return feat(box(X + x1, Y + y1, X + x2, Y + y2), id)


class PointAuditTest(unittest.TestCase):
    def test_strict_cover_radius_competition_and_face_summary(self):
        pts = fc(pt(2, 2, "unique1"), pt(3, 3, "unique2"), pt(0, 3, "edge"),
                 pt(8, 8, "overlap"), pt(8, 12, "boundary_and_interior"),
                 pt(17, 7, "nearest"), pt(100, 100, "outside"), feat(None, "empty"))
        # third separate polygon produces competing radius candidates for point 17,7
        polys = fc(poly(0, 0, 10, 12, "A"), poly(7, 7, 15, 15, "B"),
                   poly(19, 0, 25, 10, "C"), poly(50, 50, 60, 60, "D"), feat(None, "invalid"))
        r = analyze_points(pts, polys, CRS, CRS, 5, "observation")
        statuses = [c["status"] for c in r["cases"]]
        self.assertEqual(statuses, ["interior_unique", "interior_unique", "boundary_unique", "multiple_candidates",
                                    "multiple_candidates", "nearest_candidate", "no_candidate", "invalid"])
        near = r["cases"][5]
        self.assertEqual({c["source_id"] for c in near["candidates"]}, {"B", "C"})
        self.assertTrue(all(c["relation"] == "within_radius" for c in near["candidates"]))
        for c in near["candidates"]:
            self.assertAlmostEqual(c["distance_m"], 2, delta=.01)
        self.assertEqual(r["counts"]["points_valid"], 7)
        self.assertEqual(r["counts"]["points_invalid"], 1)
        self.assertEqual(r["counts"]["nearest_competing_points"], 1)
        self.assertEqual(r["counts"]["polygons_zero_direct_covering_points"], 2)
        self.assertEqual(r["counts"]["polygons_multiple_unique_interior_points"], 1)
        a, b, c, d, bad = r["polygons"]
        self.assertEqual(a["point_counts_by_evidence"], {"interior_unique": 2, "boundary_unique": 1,
            "multiple_candidates": 2, "nearest_candidate": 0, "nearest_competing": 0})
        self.assertEqual(a["point_keys_by_evidence"]["interior_unique"], ["point-000001", "point-000002"])
        self.assertEqual(c["point_counts_by_evidence"]["nearest_competing"], 1)
        self.assertIs(d["zero_direct_covering_points"], True)
        self.assertIsNone(bad["zero_direct_covering_points"])
        # Repeated source/settings serialize to identical sealed evidence.
        self.assertEqual(r["sha256"], analyze_points(pts, polys, CRS, CRS, 5)["sha256"])
        self.assertEqual(r["cases"][0]["source_geometry"], pts["features"][0]["geometry"])
        self.assertLess(abs(r["cases"][0]["geometry"]["coordinates"][0]), 180)
        json.dumps(r, allow_nan=False)

    def test_radius_disabled_counts_and_duplicates(self):
        pts = fc(pt(1, 1, "same"), pt(1, 1, "same"), pt(20, 1, "outside"),
                 feat(box(X, Y, X+1, Y+1), "wrong_type"))
        polys = fc(poly(0, 0, 10, 10, "duplicate"), poly(0, 0, 10, 10, "duplicate"))
        r = analyze_points(pts, polys, CRS, CRS, 0)
        self.assertEqual([x["status"] for x in r["cases"]],
                         ["multiple_candidates", "multiple_candidates", "no_candidate", "invalid"])
        self.assertEqual(r["counts"]["point_duplicate_id_rows"], 2)
        self.assertEqual(r["counts"]["point_duplicate_geometry_rows"], 2)
        self.assertEqual(r["counts"]["polygon_duplicate_id_rows"], 2)
        self.assertEqual(r["counts"]["polygon_duplicate_geometry_rows"], 2)
        self.assertEqual(r["counts"]["candidate_edges"], 4)
        self.assertEqual(len(r["cases"][0]["candidates"]), 2)

    def test_mixed_crs_matches_in_original_polygon_space(self):
        t = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
        p = feat(Point(*t.transform(X + 4, Y + 4)), "mixed")
        result = analyze_points(fc(p), fc(poly(0, 0, 10, 10, "zone")), None, CRS, 0)
        self.assertEqual(result["cases"][0]["status"], "interior_unique")
        self.assertEqual(result["metadata"]["point_crs_origin"], "geojson_wgs84_default")
        self.assertEqual(result["metadata"]["polygon_crs_origin"], "explicit")
        self.assertEqual(result["cases"][0]["source_geometry"], p["geometry"])
        boundary = feat(Point(*t.transform(X, Y+5)))
        r = analyze_points(fc(boundary), fc(poly(0, 0, 10, 10)), None, CRS, 1)
        self.assertTrue(r["cases"][0]["precision_notice"])

    def test_invalid_inputs_and_grid_semantics_fail_closed(self):
        pts, polys = fc(pt(1, 1), crs=CRS), fc(poly(0, 0, 10, 10), crs=CRS)
        for semantics in ("grid_centroid", "census", "unknown", None):
            with self.assertRaisesRegex(ValueError, "statistical grid centroids"):
                analyze_points(pts, polys, None, None, 0, semantics)
        for radius in (True, -1, 50001, float("nan"), "1"):
            with self.assertRaisesRegex(ValueError, "Search radius"):
                analyze_points(pts, polys, None, None, radius)
        with self.assertRaisesRegex(ValueError, "conflicts"):
            analyze_points(pts, polys, "EPSG:4326", CRS)
        with self.assertRaisesRegex(ValueError, "Invalid CRS"):
            analyze_points(fc(pt(1, 1)), polys, "not-a-crs", CRS)
        with self.assertRaisesRegex(ValueError, "FeatureCollection"):
            analyze_points({"type": "Point"}, polys)
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            analyze_points(fc(feat(Point(1, 2), props={"x": float("nan")})), polys)
        accepted = analyze_points(pts, polys, None, None, 0, "representative")
        self.assertEqual(accepted["metadata"]["point_crs_origin"], "legacy_declaration")
        self.assertTrue(any("not proof" in x for x in accepted["warnings"]))

    def test_extent_and_empty_diagnostics(self):
        with self.assertRaisesRegex(ValueError, "150 km"):
            analyze_points(fc(feat(Point(0, 0)), feat(Point(4, 0))), fc(feat(box(0, 0, .1, .1))))
        with self.assertRaisesRegex(ValueError, "antimeridian"):
            analyze_points(fc(feat(Point(-179, 0)), feat(Point(179, 0))), fc())
        r = analyze_points(fc(feat(None, "no point")), fc(feat(None, "no polygon")))
        self.assertEqual(r["counts"]["points_invalid"], 1)
        self.assertEqual(r["counts"]["polygons_invalid"], 1)
        self.assertIsNone(r["metadata"]["distance_crs"])
        no_poly = analyze_points(fc(pt(2, 2)), fc(), CRS, CRS, 5)
        self.assertEqual(no_poly["cases"][0]["status"], "no_candidate")

    def test_invalid_polygon_hole_and_source_coordinates(self):
        from shapely.geometry import Polygon
        shell = [(X,Y),(X+20,Y),(X+20,Y+20),(X,Y+20),(X,Y)]
        hole = [(X+5,Y+5),(X+15,Y+5),(X+15,Y+15),(X+5,Y+15),(X+5,Y+5)]
        invalid = Polygon([(X,Y),(X+5,Y+5),(X,Y+5),(X+5,Y),(X,Y)])
        r = analyze_points(fc(pt(10,10), pt(5,10), pt(1,1)), fc(feat(Polygon(shell, [hole])), feat(invalid)), CRS, CRS)
        self.assertEqual([c["status"] for c in r["cases"]], ["no_candidate", "boundary_unique", "interior_unique"])
        self.assertEqual(r["polygons"][1]["invalid_reason"], "invalid_geometry")
        self.assertEqual(r["counts"]["polygons_invalid"], 1)

    def test_csv_closure_and_formula_protection(self):
        pts = fc(pt(1, 1, "=bad", {"x": "=raw"}), pt(55, 55, "outside"), feat(None, "bad"))
        polys = fc(poly(0,0,10,10,"@polygon"), poly(0,0,8,8, "second"))
        r = analyze_points(pts, polys, CRS, CRS)
        rows = list(csv.DictReader(io.StringIO(export_point_csv(r))))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["point_source_id"], "'=bad")
        self.assertEqual(rows[0]["polygon_source_id"], "'@polygon")
        self.assertEqual(r["cases"][0]["source_id"], "=bad")
        self.assertEqual(r["cases"][0]["properties"]["x"], "=raw")
        self.assertEqual(rows[-2]["polygon_key"], "")
        self.assertEqual(rows[-1]["point_status"], "invalid")
        keys = {p["polygon_key"] for p in r["polygons"]}
        self.assertTrue(all(row["polygon_key"] in keys or not row["polygon_key"] for row in rows))


    def test_strict_coordinate_validation_and_export_seal(self):
        malformed = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [True, 1]}, "properties": {}}
        unclosed = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[X,Y],[X+1,Y],[X+1,Y+1],[X,Y+1]]]}, "properties": {}}
        result = analyze_points(fc(malformed, pt(1,1)), fc(unclosed, poly(0,0,10,10)), CRS, CRS)
        self.assertEqual(result["cases"][0]["invalid_reason"], "invalid_coordinate_structure")
        self.assertEqual(result["polygons"][0]["invalid_reason"], "invalid_polygon_rings")
        self.assertEqual(result["cases"][1]["status"], "interior_unique")
        pts = fc(pt(1,1)); pts["crs"] = None
        with self.assertRaisesRegex(ValueError, "null CRS"):
            analyze_points(pts, fc(poly(0,0,10,10)), None, CRS)
        result["counts"]["points_total"] = 999
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            export_point_csv(result)

if __name__ == "__main__":
    unittest.main()
