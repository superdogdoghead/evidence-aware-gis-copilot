import base64
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from pyproj import CRS, Transformer
from shapely import transform
from shapely.geometry import Polygon, box, mapping

from generic_aoi import ADMISSION_RULE, bbox_aoi_from_analysis, parse_aoi_geojson, validate_aoi_config
from generic_comparison import compare
from generic_example import example
from generic_export import export_review_csv, export_review_gpkg, sanitize_csv_cell
from generic_foundation import canonical
from generic_snapshot import geometry, markdown, project, reopen, snapshot, validate
from generic_workspace import LocalResearch
import ingest


def _geom_cfg(config, aoi=None):
    cfg = deepcopy(config)
    cfg["mapping"]["mappings"] = []
    if aoi is not None:
        cfg["aoi"] = aoi
    return cfg


def _geojson_bytes(geom, crs_name=None):
    doc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": mapping(geom)}]}
    if crs_name:
        doc["crs"] = {"type": "name", "properties": {"name": crs_name}}
    return json.dumps(doc).encode("utf8")


class G51AoiTests(unittest.TestCase):
    def test_aoi_validation_rejects_invalid_empty_and_unconfirmed_crs(self):
        # Empty FeatureCollection
        with self.assertRaisesRegex(ValueError, "no features"):
            parse_aoi_geojson(b'{"type":"FeatureCollection","features":[]}')
        # Non-polygon geometry (Point)
        pt = b'{"type":"Feature","properties":{},"geometry":{"type":"Point","coordinates":[10,50]}}'
        with self.assertRaisesRegex(ValueError, "Polygon or MultiPolygon"):
            parse_aoi_geojson(pt)
        # Self-intersecting bowtie polygon (must NOT silently repair!)
        bowtie = {
            "type": "Polygon",
            "coordinates": [[[10.0, 50.0], [10.1, 50.1], [10.1, 50.0], [10.0, 50.1], [10.0, 50.0]]],
        }
        with self.assertRaisesRegex(ValueError, "invalid"):
            parse_aoi_geojson(json.dumps(bowtie).encode("utf8"))
        # Projected coordinates without CRS declaration -> must NOT guess CRS!
        projected_no_crs = _geojson_bytes(box(390000, 5819000, 390100, 5819100))
        with self.assertRaisesRegex(ValueError, "explicit EPSG"):
            parse_aoi_geojson(projected_no_crs)
        # Same projected coordinates WITH explicit EPSG:25833 -> accepted!
        valid_proj = parse_aoi_geojson(projected_no_crs, "berlin_aoi.geojson", crs_override="EPSG:25833")
        self.assertEqual(valid_proj["crs"], "EPSG:25833")
        self.assertEqual(valid_proj["crs_units"], "metre")
        self.assertEqual(valid_proj["admission_rule"], ADMISSION_RULE)
        # Tampered AOI hash rejected
        tampered = deepcopy(valid_proj)
        tampered["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            validate_aoi_config(tampered)

    def test_aoi_admission_inside_outside_boundary_crossing_and_unclipped_iou(self):
        # generic_example.example() creates OGC:CRS84 polygons at lon in [10 + a/1000, 10 + b/1000], lat in [50, 50.001]
        # 1) Inside AOI 1:1: (0,10) vs (0,10)
        # 2) Crossing AOI boundary 1:1: (15,25) vs (15,25)  [AOI lon ends at 10.020 -> crosses!]
        # 3) Boundary-only touching AOI: (20,30) vs (20,30)  [touches lon=10.020 edge only -> excluded!]
        # 4) Outside AOI: (50,60) vs (50,60)
        # 5) Inside AOI 1:N: (-30,-20) vs (-30,-22), (-23,-20)
        # 6) Inside AOI N:1: (-50,-42), (-43,-40) vs (-50,-40)
        primary = [(-50, -42), (-43, -40), (-30, -20), (0, 10), (15, 25), (20, 30), (50, 60)]
        comparison = [(-50, -40), (-30, -22), (-23, -20), (0, 10), (15, 25), (20, 30), (50, 60)]
        bundles, config = example(intervals=(primary, comparison))

        # Polygon covering lon [9.940, 10.020], lat [49.999, 50.002] with exact vertices at (10.020, 50.0) & (10.020, 50.001)
        # so (20,30) touches the eastern boundary with 0 positive area while interior polygons sit strictly inside.
        aoi_wgs = Polygon([
            (9.940, 49.999), (10.020, 49.999), (10.020, 50.0),
            (10.020, 50.001), (10.020, 50.002), (9.940, 50.002), (9.940, 49.999),
        ])
        to_3857 = Transformer.from_crs("OGC:CRS84", "EPSG:3857", always_xy=True).transform
        aoi_3857 = parse_aoi_geojson(_geojson_bytes(transform(aoi_wgs, to_3857, interleaved=False)),
                                     "study_3857.geojson", crs_override="EPSG:3857")
        self.assertEqual(aoi_3857["crs"], "EPSG:3857")
        res_3857 = compare(bundles, _geom_cfg(config, aoi=aoi_3857))
        self.assertEqual(res_3857["summary"]["spatial_summary"]["layers"]["primary"]["in_scope"], 5)

        # Exact OGC:CRS84 AOI sharing the exact 10.020 meridian exercises exact boundary-only touching
        aoi = parse_aoi_geojson(_geojson_bytes(aoi_wgs), "study_wgs84.geojson")
        self.assertEqual(aoi["crs"], "OGC:CRS84")

        aoi_res = compare(bundles, _geom_cfg(config, aoi=aoi))
        sp = aoi_res["summary"]["spatial_summary"]
        self.assertTrue(sp["aoi"]["active"])
        self.assertEqual(sp["aoi"]["sha256"], aoi["sha256"])

        # Both sides: 7 imported, 5 admitted inside AOI (2 N:1 + 1 1:N + 1 inside 1:1 + 1 crossing 1:1),
        # 1 boundary-only excluded, 1 outside excluded, 1 crossing AOI boundary
        for role in ("primary", "comparison"):
            ly = sp["layers"][role]
            self.assertEqual(ly["imported"], 7)
            self.assertEqual(ly["in_scope"], 5)
            self.assertEqual(ly["outside_aoi"], 1)
            self.assertEqual(ly["aoi_boundary_only"], 1)
            self.assertEqual(ly["crosses_aoi_boundary"], 1)

        # Components inside AOI: 2 one_to_one, 1 one_to_many, 1 many_to_one
        self.assertEqual(sp["components"]["one_to_one"], 2)
        self.assertEqual(sp["components"]["one_to_many"], 1)
        self.assertEqual(sp["components"]["many_to_one"], 1)
        self.assertEqual(sp["components"]["crosses_aoi_boundary"], 1)

        # Crossing case retains FULL unclipped polygon -> IoU == 1.0 (not distorted by clipping!)
        crossing_case = next(c for c in aoi_res["cases"] if "crosses_aoi_boundary" in c["warnings"])
        crossing_uid = crossing_case["members"]["alkis"][0]
        edge = next(e for e in aoi_res["intersections"] if e["alkis"] == crossing_uid)
        self.assertAlmostEqual(edge["iou"], 1.0, places=9)

        # Snapshot binding & reopen roundtrip with AOI
        s_all = snapshot(bundles, _geom_cfg(config), "All sources")
        s_aoi = snapshot(bundles, _geom_cfg(config, aoi=aoi), "With AOI")
        self.assertNotEqual(s_all["sha256"], s_aoi["sha256"])
        validate(s_aoi)
        proj = project(s_aoi, {}, s_aoi["result"]["cases"][0]["id"])
        restored, status = reopen(canonical(proj), bundles)
        self.assertEqual(status, "current")
        self.assertEqual(restored["snapshot"]["sha256"], s_aoi["sha256"])
        self.assertIn("Common study area (AOI)", markdown(proj))
        self.assertIn("not proof of missing data", markdown(proj))
        # Map geometry includes AOI window outline
        map_data = geometry(bundles, _geom_cfg(config, aoi=aoi), s_aoi["result"]["cases"])
        self.assertTrue(len(map_data["window"]) > 0)

    def test_aoi_empty_admission_and_zero_candidates(self):
        bundles, config = example(intervals=([(0, 10)], [(50, 60)]))
        # AOI far away -> 0 features admitted on both sides -> no crash, rate is None
        aoi_far = parse_aoi_geojson(_geojson_bytes(box(11.0, 51.0, 11.1, 51.1)), "far.geojson")
        res_empty = compare(bundles, _geom_cfg(config, aoi=aoi_far))
        sp = res_empty["summary"]["spatial_summary"]
        self.assertEqual(sp["cases"]["total"], 0)
        self.assertIsNone(sp["layers"]["primary"]["threshold_correspondence_rate"])
        self.assertEqual(sp["layers"]["primary"]["outside_aoi"], 1)

        # AOI covering both disjoint polygons -> 0 candidates, 2 no_candidate records
        aoi_wide = parse_aoi_geojson(_geojson_bytes(box(9.99, 49.999, 10.07, 50.002)), "wide.geojson")
        res_zero = compare(bundles, _geom_cfg(config, aoi=aoi_wide))
        sp_z = res_zero["summary"]["spatial_summary"]
        self.assertEqual(sp_z["pairs"]["threshold_candidates"], 0)
        self.assertEqual(sp_z["cases"]["no_candidate_records"], 2)

        # Map bbox AOI helper
        crs = res_zero["metadata"]["analysis_crs"]
        bbox_aoi = bbox_aoi_from_analysis([-100, -100, 100, 100], crs)
        self.assertEqual(bbox_aoi["mode"], "map_bbox")
        self.assertEqual(bbox_aoi["crs"], "OGC:CRS84")


class G51GisExportTests(unittest.TestCase):
    def test_gpkg_and_csv_export_fidelity_formula_safety_and_stale_block(self):
        # Build 1:N + no_candidate pair with long integer ID and Chinese + formula-like note
        bundles, config = example(intervals=([(0, 10), (30, 40)], [(0, 8), (7, 10)]))
        # Inject oversized 64-bit integer source_id & unrelated raw attribute that must NOT be exported
        bundles["alkis"][0]["features"][0]["source_id"] = {"integer_decimal": "900719925474099312345"}
        bundles["alkis"][0]["features"][0]["attributes"]["secret_owner_name"] = "DO_NOT_EXPORT"

        aoi = parse_aoi_geojson(_geojson_bytes(box(9.99, 49.999, 10.05, 50.002)), "export_aoi.geojson")
        cfg = _geom_cfg(config, aoi=aoi)
        snap = snapshot(bundles, cfg, "GIS export check")
        cases = snap["result"]["cases"]
        c_1ton = next(c for c in cases if c["relation"] == "one_to_many")
        c_nocand = next(c for c in cases if c["relation"] == "no_candidate")
        reviews = {
            c_1ton["id"]: {
                "case": c_1ton["id"],
                "snapshot": snap["sha256"],
                "state": "Needs investigation",
                "note": "=CMD|' /C calc'!A0\n复核备注：一栋拆分为两栋",
            }
        }
        proj = project(snap, reviews, c_1ton["id"])

        # 1. Full GeoPackage export & read-back verification via sqlite3 + ingest.read_gpkg_layer
        gpkg_bytes, counts = export_review_gpkg(bundles, proj, scope="all")
        self.assertEqual(counts["cases"], 2)
        self.assertEqual(counts["primary_features"], 2)
        self.assertEqual(counts["comparison_features"], 2)
        self.assertEqual(counts["intersecting_pairs"], 2)
        self.assertEqual(counts["threshold_candidate_pairs"], 2)
        self.assertEqual(counts["below_threshold_pairs"], 0)
        self.assertEqual(counts["excluded_cross_scope_pairs"], 0)

        with TemporaryDirectory() as tmp:
            gp = Path(tmp) / "out.gpkg"
            gp.write_bytes(gpkg_bytes)
            # Check OGC GeoPackage registration and tables
            db = sqlite3.connect(gp)
            try:
                self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0x47504B47)
                contents = {r[0]: r[1] for r in db.execute("SELECT table_name, data_type FROM gpkg_contents")}
                self.assertEqual(contents, {
                    "primary_review": "features",
                    "comparison_review": "features",
                    "study_area_aoi": "features",
                    "candidate_pairs": "attributes",
                    "export_summary": "attributes",
                })
                pair_count = db.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0]
                self.assertEqual(pair_count, 2)
            finally:
                db.close()

            # Independently read back primary_review & comparison_review through ingest.read_gpkg_layer
            p_recs, p_crs, _, p_fields = ingest.read_gpkg_layer(gp, "primary_review", None)
            c_recs, c_crs, _, _ = ingest.read_gpkg_layer(gp, "comparison_review", None)
            a_recs, a_crs, _, _ = ingest.read_gpkg_layer(gp, "study_area_aoi", None)
            self.assertEqual(p_crs.to_epsg(), 4326)
            self.assertEqual(c_crs.to_epsg(), 4326)
            self.assertEqual(a_crs.to_epsg(), 4326)
            # No unrelated raw attribute exported!
            self.assertNotIn("secret_owner_name", p_fields)
            # One row per original feature (never duplicated on 1:N)
            self.assertEqual(len(p_recs), 2)
            self.assertEqual(len(c_recs), 2)
            self.assertEqual(len(a_recs), 1)
            # Verify long integer native_source_id and Chinese note preserved verbatim in GPKG
            rec_1ton = next(r[2] for r in p_recs if r[2]["case_id"] == c_1ton["id"])
            self.assertEqual(rec_1ton["native_source_id"], "900719925474099312345")
            self.assertIn("复核备注：一栋拆分为两栋", rec_1ton["review_note"])
            self.assertEqual(rec_1ton["snapshot_sha256"], snap["sha256"])
            # Geometries are valid and preserve exact original area
            for _, _, attrs, geom, issue in p_recs:
                self.assertIsNone(issue)
                self.assertTrue(geom.is_valid)
                orig = bundles["alkis"][1][attrs["feature_uid"]]
                self.assertAlmostEqual(geom.area, orig.area, places=9)

        # 2. Filtered export (only 1:N case -> 1 primary, 2 comparison, 2 pairs)
        _, f_counts = export_review_gpkg(bundles, proj, scope="filtered", case_ids=[c_1ton["id"]])
        self.assertEqual(f_counts["cases"], 1)
        self.assertEqual(f_counts["primary_features"], 1)
        self.assertEqual(f_counts["comparison_features"], 2)

        # 3. CSV export + formula injection protection
        self.assertEqual(sanitize_csv_cell("=SUM(A1)"), "'=SUM(A1)")
        self.assertEqual(sanitize_csv_cell("  +1+1"), "'  +1+1")
        self.assertEqual(sanitize_csv_cell(-12.5, numeric=True), "-12.5")
        csv_out = export_review_csv(bundles, proj, scope="all")
        feat_rows = list(csv.DictReader(io.StringIO(csv_out["features_csv"])))
        pair_rows = list(csv.DictReader(io.StringIO(csv_out["pairs_csv"])))
        self.assertEqual(len(feat_rows), 4)
        self.assertEqual(len(pair_rows), 2)
        f0 = next(r for r in feat_rows if r["source_role"] == "primary" and r["case_id"] == c_1ton["id"])
        self.assertEqual(f0["native_source_id"], "900719925474099312345")
        self.assertTrue(f0["review_note"].startswith("'=CMD|"))
        self.assertIn("复核备注：一栋拆分为两栋", f0["review_note"])

        # 4. Stale snapshot must be rejected by LocalResearch deliver for gpkg/csv
        with TemporaryDirectory() as folder:
            local = LocalResearch(folder)
            local.files.bundles = bundles
            local.current = snap
            resp = local.act("deliver", dict(kind="gpkg", snapshot=snap["sha256"],
                                             reviews=reviews, selected=c_1ton["id"], export_scope="all"))
            self.assertEqual(resp["encoding"], "base64")
            self.assertTrue(base64.b64decode(resp["data"]).startswith(b"SQLite format 3"))
            local.act("dirty", {})
            for kind in ("gpkg", "csv_features", "csv_pairs"):
                with self.assertRaisesRegex(ValueError, "Stale snapshot"):
                    local.act("deliver", dict(kind=kind, snapshot=snap["sha256"],
                                              reviews=reviews, selected=c_1ton["id"], export_scope="all"))

    def test_per_feature_crossing_and_closed_filtered_pair_export(self):
        # Primary (0,10) matches Comparison (0,8) as 1:1 (C0001), AND weakly overlaps Comparison (9.5,11.5)
        # below threshold (so Comparison (9.5,11.5) is a separate no_candidate case).
        # AOI covers lon [9.999, 10.009] -> Primary (0,10) CROSSES AOI (0..10 > 9), Comparison (0,8) is STRICTLY INSIDE,
        # and Comparison (9.5,11.5) is OUTSIDE AOI — wait: put AOI eastern edge at 10.0098 so:
        #   - Primary (0,10) crosses AOI (10 > 9.8) -> crosses_aoi_boundary = 1
        #   - Comparison (0,8) strictly inside AOI (8 < 9.8) -> crosses_aoi_boundary = 0
        #   - Comparison (9.5,11.5) crosses AOI (9.5..9.8 inside, 9.8..11.5 outside) -> admitted, crosses_aoi_boundary = 1
        bundles, config = example(intervals=([(0, 10)], [(0, 8), (9.5, 11.5)]))
        aoi = parse_aoi_geojson(_geojson_bytes(box(9.999, 49.999, 10.0098, 50.002)), "split_aoi.geojson")
        cfg = _geom_cfg(config, aoi=aoi)
        snap = snapshot(bundles, cfg, "Per-feature crossing & cross-case edge")
        sp = snap["result"]["summary"]["spatial_summary"]
        self.assertEqual(sp["layers"]["primary"]["crosses_aoi_boundary"], 1)
        self.assertEqual(sp["layers"]["comparison"]["crosses_aoi_boundary"], 1)  # Only (9.5,11.5), NOT (0,8)

        c_1to1 = next(c for c in snap["result"]["cases"] if c["relation"] == "one_to_one")
        c_nocand = next(c for c in snap["result"]["cases"] if c["relation"] == "no_candidate")
        proj = project(snap, {}, c_1to1["id"])

        # 1. All-scope export: verify per-feature crosses_aoi_boundary vs case_crosses_aoi_boundary,
        #    and verify dual primary_case_id / comparison_case_id on rejected cross-case edge.
        gpkg_all, counts_all = export_review_gpkg(bundles, proj, scope="all")
        self.assertEqual(counts_all["intersecting_pairs"], 2)
        self.assertEqual(counts_all["threshold_candidate_pairs"], 1)
        self.assertEqual(counts_all["below_threshold_pairs"], 1)
        self.assertEqual(counts_all["excluded_cross_scope_pairs"], 0)

        with TemporaryDirectory() as tmp:
            gp_all = Path(tmp) / "all.gpkg"
            gp_all.write_bytes(gpkg_all)
            p_recs, _, _, _ = ingest.read_gpkg_layer(gp_all, "primary_review", None)
            c_recs, _, _, _ = ingest.read_gpkg_layer(gp_all, "comparison_review", None)
            # In C0001: primary crosses (1), comparison (0,8) does NOT cross (0), both have case_crosses_aoi_boundary = 1!
            p_c1 = next(r[2] for r in p_recs if r[2]["case_id"] == c_1to1["id"])
            c_c1 = next(r[2] for r in c_recs if r[2]["case_id"] == c_1to1["id"])
            c_nc = next(r[2] for r in c_recs if r[2]["case_id"] == c_nocand["id"])
            self.assertEqual((p_c1["crosses_aoi_boundary"], p_c1["case_crosses_aoi_boundary"]), (1, 1))
            self.assertEqual((c_c1["crosses_aoi_boundary"], c_c1["case_crosses_aoi_boundary"]), (0, 1))
            self.assertEqual((c_nc["crosses_aoi_boundary"], c_nc["case_crosses_aoi_boundary"]), (1, 1))
            # Layer totals match spatial_summary exactly
            self.assertEqual(sum(r[2]["crosses_aoi_boundary"] for r in p_recs), sp["layers"]["primary"]["crosses_aoi_boundary"])
            self.assertEqual(sum(r[2]["crosses_aoi_boundary"] for r in c_recs), sp["layers"]["comparison"]["crosses_aoi_boundary"])

            db = sqlite3.connect(gp_all)
            try:
                db.row_factory = sqlite3.Row
                pairs = [dict(r) for r in db.execute("SELECT * FROM candidate_pairs")]
                self.assertEqual(len(pairs), 2)
                accepted = next(r for r in pairs if r["threshold_accepted"] == 1)
                rejected = next(r for r in pairs if r["threshold_accepted"] == 0)
                self.assertEqual((accepted["primary_case_id"], accepted["comparison_case_id"], accepted["same_case"]),
                                 (c_1to1["id"], c_1to1["id"], 1))
                self.assertEqual((rejected["primary_case_id"], rejected["comparison_case_id"], rejected["same_case"]),
                                 (c_1to1["id"], c_nocand["id"], 0))
            finally:
                db.close()

            # 2. Single-case filtered export (ONLY C0001): must be relationally closed (no dangling edge to c_nocand)
            #    and explicitly summarize the 1 excluded cross-scope below-threshold edge!
            gpkg_filt, counts_filt = export_review_gpkg(bundles, proj, scope="filtered", case_ids=[c_1to1["id"]])
            self.assertEqual(counts_filt["cases"], 1)
            self.assertEqual(counts_filt["primary_features"], 1)
            self.assertEqual(counts_filt["comparison_features"], 1)
            self.assertEqual(counts_filt["intersecting_pairs"], 1)
            self.assertEqual(counts_filt["threshold_candidate_pairs"], 1)
            self.assertEqual(counts_filt["below_threshold_pairs"], 0)
            self.assertEqual(counts_filt["excluded_cross_scope_pairs"], 1)
            self.assertEqual(counts_filt["excluded_cross_scope_threshold_pairs"], 0)
            self.assertEqual(counts_filt["excluded_cross_scope_below_threshold_pairs"], 1)

            gp_filt = Path(tmp) / "filt.gpkg"
            gp_filt.write_bytes(gpkg_filt)
            pf_recs, _, _, _ = ingest.read_gpkg_layer(gp_filt, "primary_review", None)
            cf_recs, _, _, _ = ingest.read_gpkg_layer(gp_filt, "comparison_review", None)
            pf_uids = {r[2]["feature_uid"] for r in pf_recs}
            cf_uids = {r[2]["feature_uid"] for r in cf_recs}
            db = sqlite3.connect(gp_filt)
            try:
                db.row_factory = sqlite3.Row
                fpairs = [dict(r) for r in db.execute("SELECT * FROM candidate_pairs")]
                self.assertEqual(len(fpairs), 1)
                self.assertIn(fpairs[0]["primary_feature_uid"], pf_uids)
                self.assertIn(fpairs[0]["comparison_feature_uid"], cf_uids)
                esum = dict(db.execute("SELECT * FROM export_summary").fetchone())
                self.assertEqual(esum["intersecting_pairs"], 1)
                self.assertEqual(esum["threshold_candidate_pairs"], 1)
                self.assertEqual(esum["excluded_cross_scope_pairs"], 1)
                self.assertEqual(esum["excluded_cross_scope_below_threshold_pairs"], 1)
            finally:
                db.close()

            # CSV filtered export matches GPKG closure identically
            csv_filt = export_review_csv(bundles, proj, scope="filtered", case_ids=[c_1to1["id"]])
            self.assertEqual(csv_filt["counts"], counts_filt)
            f_rows = list(csv.DictReader(io.StringIO(csv_filt["features_csv"])))
            p_rows = list(csv.DictReader(io.StringIO(csv_filt["pairs_csv"])))
            self.assertEqual(len(f_rows), 2)
            self.assertEqual(len(p_rows), 1)
            self.assertEqual(p_rows[0]["primary_case_id"], c_1to1["id"])
            self.assertEqual(p_rows[0]["comparison_case_id"], c_1to1["id"])
            self.assertEqual(p_rows[0]["threshold_accepted"], "1")


if __name__ == "__main__":
    unittest.main()
