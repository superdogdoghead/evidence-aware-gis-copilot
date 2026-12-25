from copy import deepcopy
import json
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import box, mapping

from generic_aoi import parse_aoi_geojson
from generic_comparison import compare
from generic_example import example
from generic_foundation import revise, revision
from generic_preflight import preflight_report
from generic_snapshot import markdown, project, snapshot
from generic_workspace import LocalResearch


def _aoi_bytes(geom):
    return json.dumps({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {}, "geometry": mapping(geom)}],
    }).encode("utf8")


class G52PreflightTests(unittest.TestCase):
    def test_convertible_units_and_exact_denominator_parity(self):
        bundles, config = example(12, 1220, ("m", "cm"), intervals=([(0, 10), (30, 40)], [(0, 10)]))
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)

        self.assertEqual(pf["denominators"]["primary"], {"full_layer": 2, "in_scope": 2, "one_to_one_candidates": 1})
        self.assertEqual(pf["denominators"]["comparison"], {"full_layer": 1, "in_scope": 1, "one_to_one_candidates": 1})
        row = pf["readiness"][0]
        self.assertEqual(row["status"], "conditionally_comparable")
        self.assertEqual(row["expected_evaluable_1to1"], res["summary"]["by_mapping"]["survey-pair"]["comparable"])
        self.assertIn("Controlled registry", row["unit_conversion"])
        self.assertIn("does not confirm real-world entity identity", row["disclaimer"])
        self.assertIsNone(pf["summary"]["zero_comparable_notice"])

        # Markdown includes preflight summary bound to config
        snap = snapshot(bundles, config, "Convertible units preflight")
        proj = project(snap, {}, snap["result"]["cases"][0]["id"])
        md = markdown(proj)
        self.assertIn("### 2b. Attribute comparability preflight", md)
        self.assertIn("Conditionally comparable", md)

    def test_incompatible_dimensions_unknown_unit_and_mixed_numeric(self):
        # 1. Incompatible dimensions (kWh vs MW -> MW not in registry; ha vs m -> dimension mismatch)
        for units, expected_reason in ((("kWh", "MW"), "unit_not_in_registry"), (("ha", "m"), "unit_dimension_mismatch")):
            bundles, config = example(10, 20, units)
            res = compare(bundles, config)
            pf = preflight_report(bundles, config, res)
            row = pf["readiness"][0]
            self.assertEqual(row["status"], "incompatible")
            self.assertIn(expected_reason, row["reasons"])
            self.assertEqual(row["expected_evaluable_1to1"], 0)
            self.assertIsNotNone(pf["summary"]["zero_comparable_notice"])

        # 2. Mixed numeric string under native parsing
        bundles, config = example("14.5", 46, ("m", "ft"), parsing="native")
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        row = pf["readiness"][0]
        self.assertEqual(row["status"], "incompatible")
        self.assertIn("mixed_numeric_strings", row["reasons"])
        self.assertIn("type_mismatch", row["reasons"])

        # 3. Unknown unit -> needs_definition
        bundles, config = example(14, 46, ("m", "ft"))
        m = config["mapping"]["mappings"][0]
        m["units"] = {"status": "unknown", "primary": None, "comparison": None}
        m["revision"] = revision(m)
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        self.assertEqual(pf["readiness"][0]["status"], "needs_definition")
        self.assertIn("unit_unknown", pf["readiness"][0]["reasons"])

    def test_missing_values_taxonomy_unverified_and_missing_declaration_terms(self):
        # 1. All-null values in 1:1 -> missing_field
        bundles, config = example(None, 46, ("m", "ft"))
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        self.assertEqual(pf["readiness"][0]["status"], "missing_field")
        self.assertIn("all_missing_in_1to1", pf["readiness"][0]["reasons"])

        # 2. Categorical / taxonomy unverified (never auto-confirmed, 0 comparable · N/A)
        bundles, config = example("residential", "residential", (None, None), kind="categorical", declared=False)
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        row = pf["readiness"][0]
        self.assertEqual(row["status"], "needs_definition")
        self.assertIn("taxonomy_unverified", row["reasons"])
        self.assertEqual(row["expected_evaluable_1to1"], 0)
        self.assertEqual(res["summary"]["overall"]["comparable"], 0)
        self.assertIsNone(res["summary"]["overall"]["disagreement_rate"])
        self.assertIn("0 comparable", pf["summary"]["zero_comparable_notice"])

        # 3. Missing temporal_basis & statistical_object specifically diagnosed
        bundles, config = example(14, 46, ("m", "ft"))
        m = config["mapping"]["mappings"][0]
        m["declaration"]["temporal_basis"] = None
        m["declaration"]["statistical_object"] = "unknown"
        m["revision"] = revision(m)
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        row = pf["readiness"][0]
        self.assertEqual(row["status"], "needs_definition")
        self.assertIn("temporal_basis_unverified", row["reasons"])
        self.assertIn("spatial_object_or_aggregation_unverified", row["reasons"])

    def test_zero_candidates_aoi_scope_change_and_no_auto_confirmation(self):
        # 1. Zero 1:1 candidates -> observe_only & 0 comparable
        bundles, config = example(12, 1220, ("m", "cm"), intervals=([(0, 10)], [(50, 60)]))
        res = compare(bundles, config)
        pf = preflight_report(bundles, config, res)
        self.assertEqual(pf["readiness"][0]["status"], "observe_only")
        self.assertIn("zero_one_to_one_candidates", pf["readiness"][0]["reasons"])
        self.assertEqual(pf["readiness"][0]["expected_evaluable_1to1"], 0)

        # 2. AOI scope change updates all 3 denominators and preflight binding
        bundles2, config2 = example(12, 1220, ("m", "cm"), intervals=([(0, 10), (40, 50)], [(0, 10), (40, 50)]))
        res_all = compare(bundles2, config2)
        pf_all = preflight_report(bundles2, config2, res_all)
        self.assertEqual(pf_all["denominators"]["primary"], {"full_layer": 2, "in_scope": 2, "one_to_one_candidates": 2})

        aoi = parse_aoi_geojson(_aoi_bytes(box(9.999, 49.999, 10.015, 50.002)), "sub_aoi.geojson")
        cfg_aoi = deepcopy(config2)
        cfg_aoi["aoi"] = aoi
        res_aoi = compare(bundles2, cfg_aoi)
        pf_aoi = preflight_report(bundles2, cfg_aoi, res_aoi)
        self.assertEqual(pf_aoi["denominators"]["primary"], {"full_layer": 2, "in_scope": 1, "one_to_one_candidates": 1})
        self.assertNotEqual(pf_all["binding"], pf_aoi["binding"])
        self.assertEqual(pf_aoi["aoi_sha256"], aoi["sha256"])

        # 3. Pending mapping never auto-confirmed by preflight; stale snapshot preflight rejected
        cfg_pending = deepcopy(config2)
        cfg_pending["mapping"]["mappings"][0] = revise(cfg_pending["mapping"]["mappings"][0])
        res_p = compare(bundles2, cfg_pending)
        pf_p = preflight_report(bundles2, cfg_pending, res_p)
        self.assertEqual(pf_p["readiness"][0]["status"], "pending_pairing")
        self.assertEqual(cfg_pending["mapping"]["mappings"][0]["confirmation"], "pending")
        self.assertTrue(all(s["confirmation"] == "pending" and s["semantic"] == "unverified" for s in pf_p["suggestions"]))

        with TemporaryDirectory() as folder:
            local = LocalResearch(folder)
            local.files.bundles = bundles2
            snap = snapshot(bundles2, config2, "Preflight binding check")
            local.current = snap
            local.act("dirty", {})
            with self.assertRaisesRegex(ValueError, "Stale snapshot"):
                local.act("preflight", dict(snapshot=snap["sha256"], rows=[],
                                            scopes=config2["scopes"], rule=config2["rule"]))


if __name__ == "__main__":
    unittest.main()
