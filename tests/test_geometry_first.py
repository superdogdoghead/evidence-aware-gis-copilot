import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from generic_comparison import compare
from generic_example import example
from generic_foundation import canonical
from generic_snapshot import markdown, project, reopen, snapshot, validate
from generic_workspace import LocalResearch


def geom_only_config(config):
    out = json.loads(json.dumps(config))
    out["mapping"]["mappings"] = []
    return out


class GeometryFirstTests(unittest.TestCase):
    def test_geometry_only_no_mappings_and_zero_evaluations(self):
        bundles, config = example()
        cfg = geom_only_config(config)
        result = compare(bundles, cfg)
        self.assertEqual(result["facts"], [])
        overall = result["summary"]["overall"]
        self.assertEqual(overall["evaluations"], 0)
        self.assertEqual(overall["comparable"], 0)
        self.assertIsNone(overall["disagreement_rate"])
        attr = result["summary"]["attribute_comparison"]
        self.assertEqual(attr["status"], "not_configured")
        self.assertEqual(attr["mapping_count"], 0)
        self.assertIsNone(attr["disagreement_rate"])

        snap = snapshot(bundles, cfg, "Geometry-only correspondence")
        validate(snap)
        key = snap["result"]["cases"][0]["id"]
        proj = project(snap, {key: dict(case=key, snapshot=snap["sha256"],
                       state="Needs investigation", note="Check footprint alignment")}, key)
        restored, status = reopen(canonical(proj), bundles)
        self.assertEqual(status, "current")
        self.assertEqual(restored["snapshot"]["sha256"], snap["sha256"])

        with TemporaryDirectory() as folder:
            local = LocalResearch(folder)
            for role, name, layer in (("alkis", "controlled-primary.geojson", "Features"),
                                      ("osm", "controlled-comparison.gpkg", "survey_buildings")):
                path = Path(__file__).resolve().parents[1] / "fixtures" / name
                with path.open("rb") as stream:
                    token = local.stage(role, name, stream, path.stat().st_size)["token"]
                local.act("open", dict(role=role, token=token, layer=layer, crs="EPSG:25833"))
            resp = local.act("compare", dict(objective="Geometry-only workspace check", rows=[],
                                             scopes=cfg["scopes"], rule=cfg["rule"]))
            self.assertEqual(resp["status"], "current")
            self.assertEqual(resp["project"]["snapshot"]["result"]["facts"], [])
            self.assertEqual(resp["project"]["snapshot"]["result"]["summary"]["overall"]["evaluations"], 0)
            delivered = local.act("deliver", dict(kind="project", snapshot=resp["project"]["snapshot"]["sha256"],
                                                  reviews={}, selected=resp["project"]["selected"]))
            self.assertIn("spatial_summary", delivered["text"])

    def test_geometry_only_relations_and_explicit_statistics(self):
        # Construct intervals along x-axis (height=10m each):
        # 1) one_to_one (strong): (0,10) vs (0,10)
        # 2) one_to_one (weak_overlap, IoU=0.3 < 0.5, passes larger_fraction=1.0>=0.65 & smaller_fraction=0.3>=0.10): (20,30) vs (20,23)
        # 3) one_to_many: (40,50) vs (40,48), (47,50)
        # 4) many_to_one: (60,68), (67,70) vs (60,70)
        # 5) boundary_only touching: (80,90) vs (90,100) -> 0 positive area -> both no_candidate
        # 6) completely disjoint: (110,120) vs (130,140) -> both no_candidate
        primary = [(0, 10), (20, 30), (40, 50), (60, 68), (67, 70), (80, 90), (110, 120)]
        comparison = [(0, 10), (20, 23), (40, 48), (47, 50), (60, 70), (90, 100), (130, 140)]
        bundles, config = example(intervals=(primary, comparison))
        cfg = geom_only_config(config)
        result = compare(bundles, cfg)
        sp = result["summary"]["spatial_summary"]

        # Pairs: 1 (1:1) + 1 (weak 1:1) + 2 (1:N) + 2 (N:1) = 6 positive-area threshold candidates + 1 boundary_only = 7 raw
        self.assertEqual(sp["pairs"]["raw_intersecting"], 7)
        self.assertEqual(sp["pairs"]["positive_area"], 6)
        self.assertEqual(sp["pairs"]["boundary_only"], 1)
        self.assertEqual(sp["pairs"]["threshold_candidates"], 6)
        self.assertEqual(sp["pairs"]["below_threshold_positive_area"], 0)

        # Components: 2 one_to_one (1 weak), 1 one_to_many, 1 many_to_one -> 4 candidate components
        self.assertEqual(sp["components"]["total_with_candidates"], 4)
        self.assertEqual(sp["components"]["one_to_one"], 2)
        self.assertEqual(sp["components"]["one_to_many"], 1)
        self.assertEqual(sp["components"]["many_to_one"], 1)
        self.assertEqual(sp["components"]["ambiguous_many_to_many"], 0)
        self.assertEqual(sp["components"]["weak_overlap_one_to_one"], 1)

        # Cases: 4 candidate components + 4 no_candidate records (2 primary + 2 comparison) = 8 total
        self.assertEqual(sp["cases"]["candidate_components"], 4)
        self.assertEqual(sp["cases"]["no_candidate_records"], 4)
        self.assertEqual(sp["cases"]["total"], 8)
        self.assertEqual(result["summary"]["case_count"], 8)

        # Layer denominators
        p_layer = sp["layers"]["primary"]
        c_layer = sp["layers"]["comparison"]
        self.assertEqual((p_layer["imported"], p_layer["valid_geometry"], p_layer["in_scope"]), (7, 7, 7))
        self.assertEqual((p_layer["in_candidate_components"], p_layer["in_one_to_one"],
                          p_layer["in_complex_components"], p_layer["no_candidate"]), (5, 2, 3, 2))
        self.assertAlmostEqual(p_layer["threshold_correspondence_rate"], 5 / 7)
        self.assertEqual((c_layer["imported"], c_layer["valid_geometry"], c_layer["in_scope"]), (7, 7, 7))
        self.assertEqual((c_layer["in_candidate_components"], c_layer["in_one_to_one"],
                          c_layer["in_complex_components"], c_layer["no_candidate"]), (5, 2, 3, 2))
        self.assertEqual(result["summary"]["overall"]["evaluations"], 0)
        self.assertIsNone(result["summary"]["overall"]["disagreement_rate"])

    def test_geometry_only_zero_candidates_and_empty_scope(self):
        bundles, config = example(intervals=([(0, 10)], [(50, 60)]))
        cfg = geom_only_config(config)
        result = compare(bundles, cfg)
        sp = result["summary"]["spatial_summary"]
        self.assertEqual(sp["pairs"]["raw_intersecting"], 0)
        self.assertEqual(sp["pairs"]["threshold_candidates"], 0)
        self.assertEqual(sp["components"]["total_with_candidates"], 0)
        self.assertEqual(sp["cases"]["no_candidate_records"], 2)
        self.assertEqual(sp["cases"]["total"], 2)
        self.assertEqual(sp["layers"]["primary"]["threshold_correspondence_rate"], 0.0)
        self.assertEqual(result["summary"]["overall"]["evaluations"], 0)
        self.assertIsNone(result["summary"]["overall"]["disagreement_rate"])

        # Empty scope on primary -> denominator 0 must not crash or yield 0.0
        cfg["scopes"]["primary"] = dict(mode="filter", field="include", value="nonexistent")
        empty_res = compare(bundles, cfg)
        p_layer = empty_res["summary"]["spatial_summary"]["layers"]["primary"]
        self.assertEqual(p_layer["imported"], 1)
        self.assertEqual(p_layer["valid_geometry"], 1)
        self.assertEqual(p_layer["in_scope"], 0)
        self.assertEqual(p_layer["excluded_total"], 1)
        self.assertEqual(p_layer["exclusions"], {"scope_filter": 1})
        self.assertIsNone(p_layer["threshold_correspondence_rate"])
        self.assertIsNone(p_layer["one_to_one_rate"])

    def test_geometry_only_stale_snapshot_and_reopen_fingerprint(self):
        bundles, config = example(intervals=([(0, 10), (20, 30)], [(0, 10), (20, 23)]))
        cfg = geom_only_config(config)
        snap = snapshot(bundles, cfg, "Geometry-only")
        key = snap["result"]["cases"][0]["id"]
        proj = project(snap, {key: dict(case=key, snapshot=snap["sha256"],
                       state="Review completed", note="Verified geometry overlap")}, key)
        restored, status = reopen(canonical(proj), bundles)
        self.assertEqual(status, "current")
        self.assertEqual(restored["snapshot"]["sha256"], snap["sha256"])

        # Changing rule threshold invalidates old snapshot binding
        cfg_changed = json.loads(json.dumps(cfg))
        cfg_changed["rule"]["iou"] = 0.9
        other = snapshot(bundles, cfg_changed, "Geometry-only")
        self.assertNotEqual(other["sha256"], snap["sha256"])
        with self.assertRaises(ValueError):
            project(other, proj["reviews"], key)

        # Wrong source -> source mismatch; no sources -> sources unavailable
        self.assertEqual(reopen(canonical(proj))[1], "sources unavailable")
        self.assertEqual(reopen(canonical(proj), example(99)[0])[1], "source mismatch")

    def test_geometry_only_markdown_quality_summary(self):
        bundles, config = example(intervals=([(0, 10), (30, 40)], [(0, 10)]))
        cfg = geom_only_config(config)
        snap = snapshot(bundles, cfg, "Geometry-only QA")
        key = snap["result"]["cases"][0]["id"]
        proj = project(snap, {key: dict(case=key, snapshot=snap["sha256"],
                       state="Needs investigation", note="Boundary shift")}, key)
        md = markdown(proj)
        self.assertIn("## Quality summary", md)
        self.assertIn("### 1. Spatial correspondence (geometry-first)", md)
        self.assertIn("### 2. Attribute comparison status", md)
        self.assertIn("Geometry-only mode", md)
        self.assertIn("Disagreement rate: N/A", md)
        self.assertIn("does not establish", md)
        self.assertIn("not proof of missing data", md)
        self.assertIn("1 candidate components", md)
        self.assertIn("1 no-candidate records", md)
        self.assertIn(snap["sha256"], md)
        self.assertIn("Boundary shift", md)


if __name__ == "__main__":
    unittest.main()
