import copy
import hashlib
import io
import json
import unittest
from zipfile import ZipFile

from generic_controlled_grid_benchmark import run_controlled, reopen_controlled
from generic_research_bundle import ARTIFACTS, build_bundle, with_bundle
from test_controlled_grid_benchmark import args

class ResearchBundleTests(unittest.TestCase):
    def test_exact_package_and_reopen(self):
        p = args()
        result = run_controlled(**p)
        original = copy.deepcopy(result)
        archive = build_bundle(result)
        self.assertEqual(result, original)
        self.assertEqual(archive, build_bundle(result))
        with ZipFile(io.BytesIO(archive)) as z:
            self.assertIsNone(z.testzip())
            m = json.loads(z.read("manifest.json"))
            self.assertEqual(set(z.namelist()), set(m["artifacts"]) | {"manifest.json"})
            self.assertFalse(m["raw_inputs_included"])
            self.assertEqual(m["metrics"], result["result"]["paired_import"]["full_metrics"])
            self.assertEqual(m["result_sha256"], result["result"]["sha256"])
            self.assertEqual(m["inputs"]["fine"]["selected_csv_sha256"], result["result"]["fine_csv_bytes_sha256"])
            self.assertEqual(m["inputs"]["weight"]["original_geotiff_sha256"], result["result"]["controlled_benchmark"]["raster_raw_sha256"])
            for name, info in m["artifacts"].items():
                data = z.read(name)
                self.assertEqual(len(data), info["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), info["sha256"])
            for key, name in ARTIFACTS.items():
                self.assertEqual(z.read(name), result[key].encode("utf-8"))
            project = json.loads(z.read("project.json"))
            self.assertEqual(project["evidence_bytes_sha256"], hashlib.sha256(z.read(ARTIFACTS["evidence_json"])).hexdigest())
            self.assertEqual(reopen_controlled(p, project["evidence"]), result)
            self.assertEqual(build_bundle(reopen_controlled(p, project["evidence"])), archive)
    def test_optional_coarse_omission_is_explicit(self):
        p = args()
        p["reconciliation"]["coarse_raw"] = None
        r = run_controlled(**p)
        with ZipFile(io.BytesIO(build_bundle(r))) as z:
            m = json.loads(z.read("manifest.json"))
            self.assertIsNone(m["inputs"]["coarse"])
            self.assertIsNone(m["totals"]["official_coarse_total"])

    def test_rejects_modified_artifact_and_plain_reconciliation(self):
        result = run_controlled(**args())
        result["target_geojson"] += " "
        self.assertRaisesRegex(ValueError, "fingerprint", build_bundle, result)
        self.assertIn("research_bundle_error", with_bundle(result))
        self.assertNotIn("research_bundle_base64", with_bundle(result))
        result["result"].pop("controlled_benchmark")
        self.assertRaisesRegex(ValueError, "controlled", build_bundle, result)
