from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unittest

import evaluation.verify_baseline as vb
from generic_example import example
from generic_foundation import canonical
from generic_snapshot import markdown, project, reopen, snapshot


class G42CrossPlatformBaselineTests(unittest.TestCase):
    def setUp(self):
        self.evidence = vb.recorded_outcomes()["evidence_packet"]
        self.okey = next(k for k in self.evidence["facts"] if k.startswith("P01-O@"))
        self.hkey = next(k for k in self.evidence["facts"] if k.startswith("P01-H@"))

    def test_exact_match_passes(self):
        vb.assert_evidence_packet_equivalent(deepcopy(self.evidence), self.evidence)

    def test_tiny_cross_platform_geometry_float_drift_passes(self):
        shifted = deepcopy(self.evidence)
        pair = shifted["facts"][self.okey]["strongest_pair"][0]
        pair["iou"] += 1e-12
        pair["intersection_m2"] -= 2e-10
        pair["alkis_overlap_ratio"] += 5e-12
        pair["osm_overlap_ratio"] -= 5e-12
        pair["area_difference_m2"] += 3.61e-9  # Measured Linux glibc vs Windows MSVC cancellation
        vb.assert_evidence_packet_equivalent(shifted, self.evidence)

    def test_large_geometry_drift_rejected(self):
        for field, delta in (("iou", 1e-5), ("area_difference_m2", 1e-5)):
            drifted = deepcopy(self.evidence)
            drifted["facts"][self.okey]["strongest_pair"][0][field] += delta
            with self.assertRaisesRegex(AssertionError, "Geometry metric drift"):
                vb.assert_evidence_packet_equivalent(drifted, self.evidence)

    def test_nonfinite_geometry_float_rejected(self):
        bad = deepcopy(self.evidence)
        bad["facts"][self.okey]["strongest_pair"][0]["intersection_m2"] = float("nan")
        with self.assertRaisesRegex(AssertionError, "Geometry metric drift"):
            vb.assert_evidence_packet_equivalent(bad, self.evidence)

    def test_non_geometry_float_requires_exact_equality(self):
        bad = deepcopy(self.evidence)
        bad["facts"][self.hkey]["verified_unit_expression"]["comparison_m"] += 1e-12
        with self.assertRaisesRegex(AssertionError, "Exact float mismatch"):
            vb.assert_evidence_packet_equivalent(bad, self.evidence)

    def test_accepted_boolean_flip_rejected(self):
        bad = deepcopy(self.evidence)
        bad["facts"][self.okey]["strongest_pair"][0]["accepted"] = False
        with self.assertRaisesRegex(AssertionError, "Value mismatch"):
            vb.assert_evidence_packet_equivalent(bad, self.evidence)

    def test_frozen_file_hashes_intact(self):
        root = Path(__file__).resolve().parents[1]
        for rel, digest in vb.HASHES.items():
            self.assertEqual(sha256((root / rel).read_bytes()).hexdigest(), digest, rel)


class G42HistoricalReviewPersistenceTests(unittest.TestCase):
    def test_historical_reviews_persist_and_validate_on_reopen(self):
        bundles, config = example()
        config["mapping"]["mappings"] = []
        s1 = snapshot(bundles, config, "Initial geometry")
        key = s1["result"]["cases"][0]["id"]
        old_reviews = {key: dict(case=key, snapshot=s1["sha256"],
                                 state="Needs investigation", note="Old threshold note")}
        cfg2 = deepcopy(config)
        cfg2["rule"]["iou"] = 0.9
        s2 = snapshot(bundles, cfg2, "Stricter geometry")
        history = [dict(snapshot=s1["sha256"], objective=s1["objective"], reviews=old_reviews)]

        proj = project(s2, {}, s2["result"]["cases"][0]["id"], history=history)
        self.assertEqual(proj["history"], history)
        restored, status = reopen(canonical(proj), bundles)
        self.assertEqual(status, "current")
        self.assertEqual(restored["history"], history)
        self.assertIn("Historical review archive", markdown(proj))
        self.assertIn("Old threshold note", markdown(proj))

        # Tampering with historical note breaks project integrity seal
        with self.assertRaises(ValueError):
            reopen(canonical(proj).replace("Old threshold note", "Tampered note"), bundles)

        # Active snapshot SHA cannot be smuggled into history
        bad_history = [dict(snapshot=s2["sha256"], objective=s2["objective"],
                            reviews={key: dict(case=key, snapshot=s2["sha256"],
                                               state="Review completed", note="Wrong")})]
        with self.assertRaisesRegex(ValueError, "must differ"):
            project(s2, {}, s2["result"]["cases"][0]["id"], history=bad_history)

        # Duplicate snapshot SHA entries in history are rejected
        with self.assertRaisesRegex(ValueError, "Duplicate historical review snapshot"):
            project(s2, {}, s2["result"]["cases"][0]["id"], history=history + history)


if __name__ == "__main__":
    unittest.main()
