"""Review delivery contract: deterministic, source-bound, explicit scope."""
from contextlib import closing
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
import xml.etree.ElementTree as ET

from generic_example import example
from generic_polygon_bundle import build_polygon_bundle
from generic_snapshot import project, reopen, snapshot
from generic_workspace import LocalResearch


class PolygonBundleTests(unittest.TestCase):
    def setUp(self):
        self.bundles, cfg = example(intervals=([(0, 10), (20, 30)], [(0, 5), (5, 10), (20, 30)]))
        s = snapshot(self.bundles, cfg, "Public synthetic review")
        ids = [c["id"] for c in s["result"]["cases"]]
        self.ids = ids
        self.p = project(s, {ids[0]: dict(snapshot=s["sha256"], case=ids[0],
                                         state="Needs investigation", note="=check, not identity")}, ids[0])

    def test_bundle_determinism_manifest_and_scope(self):
        raw, counts = build_polygon_bundle(self.bundles, self.p, scope="filtered", case_ids=self.ids[:1])
        self.assertEqual(raw, build_polygon_bundle(self.bundles, self.p, scope="filtered", case_ids=self.ids[:1])[0])
        self.assertEqual(counts["cases"], 1)
        with ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()), 9)
            m = json.loads(z.read("manifest.json"))
            self.assertEqual(m["project_scope"], "all_cases")
            self.assertEqual(m["gis_export_scope"], "filtered")
            self.assertEqual(m["snapshot_sha256"], self.p["snapshot"]["sha256"])
            self.assertEqual(m["gis_counts"], counts)
            self.assertFalse(m["original_source_file_bytes_included"])
            self.assertEqual(m["qgis_project"], "review.qgs")
            qgs=ET.fromstring(z.read("review.qgs"))
            self.assertEqual(len(qgs.findall("projectlayers/maplayer")),4)
            self.assertTrue(all(n.text.startswith("./gis/review-layers.gpkg|layername=") for n in qgs.findall(".//datasource")))
            self.assertEqual(len(qgs.findall("relations/relation")),2)
            for name, info in m["files"].items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), info["sha256"])
                self.assertEqual(len(z.read(name)), info["bytes"])
            saved, status = reopen(z.read("project.json").decode(), self.bundles)
            self.assertEqual(saved, self.p)
            self.assertEqual(status, "current")
            self.assertEqual(json.loads(z.read("evidence.json"))["snapshot"], self.p["snapshot"])
            feats = list(csv.DictReader(io.StringIO(z.read("gis/review-features.csv").decode())))
            self.assertEqual(len(feats), counts["primary_features"] + counts["comparison_features"])
            self.assertTrue(all(f["case_id"] == self.ids[0] for f in feats))
            self.assertTrue(all(f["review_note"].startswith("'=") for f in feats))
            with TemporaryDirectory() as tmp:
                f = Path(tmp) / "read.gpkg"
                f.write_bytes(z.read("gis/review-layers.gpkg"))
                with closing(sqlite3.connect(f)) as db:
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0],
                                     counts["intersecting_pairs"])
            self.assertIn("ALL cases", z.read("README.txt").decode())

    def test_portable_project_closes_sqlite_before_temp_cleanup(self):
        # sqlite3.Connection's context manager commits/rolls back; it does not
        # close. An open file handle blocks TemporaryDirectory cleanup on Windows.
        from unittest.mock import patch
        from generic_export import export_review_gpkg
        from generic_qgis_project import portable_qgis_project
        gpkg, counts = export_review_gpkg(self.bundles, self.p)
        real_connect = sqlite3.connect
        connections = []
        def tracked(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            connections.append(connection)
            return connection
        with patch("generic_qgis_project.sqlite3.connect", side_effect=tracked):
            self.assertTrue(portable_qgis_project(gpkg, self.p["snapshot"], counts))
            with self.assertRaises(sqlite3.DatabaseError):
                portable_qgis_project(b"invalid database", self.p["snapshot"], counts)
        self.assertEqual(len(connections), 2)
        for connection in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_empty_filter_and_bad_case(self):
        raw, counts = build_polygon_bundle(self.bundles, self.p, scope="filtered", case_ids=[])
        self.assertEqual(counts["cases"], 0)
        self.assertTrue(raw)
        with ZipFile(io.BytesIO(raw)) as z:
            qgs=ET.fromstring(z.read("review.qgs"))
            self.assertIsNone(qgs.find("ProjectViewSettings/DefaultViewExtent"))
        with self.assertRaises(ValueError):
            build_polygon_bundle(self.bundles, self.p, scope="filtered", case_ids=["not-a-case"])

    def test_mixed_demo_guard_in_server(self):
        with TemporaryDirectory() as tmp:
            local = LocalResearch(Path(tmp))
            local.act("demo", {})
            # Represent a successfully replaced primary role: both slots loaded,
            # but one may still be an automatically loaded synthetic source.
            local.demo_roles.discard("alkis")
            with self.assertRaisesRegex(ValueError, "remaining synthetic layer"):
                local.act("compare", {"rows": [], "objective": "User question",
                    "scopes": {"primary": {"mode": "all"}, "comparison": {"mode": "all"}},
                    "rule": {"min_area_m2": 4, "iou": .5, "larger_fraction": .65, "smaller_fraction": .1}})

    def test_stale_delivery_rejected(self):
        with TemporaryDirectory() as tmp:
            local = LocalResearch(Path(tmp))
            local.files.bundles = self.bundles
            local.current = self.p["snapshot"]
            reply = local.act("deliver", dict(kind="bundle", snapshot=self.p["snapshot"]["sha256"],
                                             reviews=self.p["reviews"], selected=self.p["selected"]))
            self.assertEqual(reply["mime"], "application/zip")
            local.current = None
            with self.assertRaises(ValueError):
                local.act("deliver", dict(kind="bundle", snapshot=self.p["snapshot"]["sha256"],
                                          reviews=self.p["reviews"], selected=self.p["selected"]))


if __name__ == "__main__":
    unittest.main()
