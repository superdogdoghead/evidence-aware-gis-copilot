from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unittest

import evaluation.verify_baseline as vb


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
        pair["area_difference_m2"] += 1e-11
        vb.assert_evidence_packet_equivalent(shifted, self.evidence)

    def test_large_geometry_drift_rejected(self):
        drifted = deepcopy(self.evidence)
        drifted["facts"][self.okey]["strongest_pair"][0]["iou"] += 1e-5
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


if __name__ == "__main__":
    unittest.main()
