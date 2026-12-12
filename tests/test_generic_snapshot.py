import unittest
from unittest.mock import patch

from generic_example import example
from generic_foundation import canonical, explore, revise
from generic_comparison import spatial_settings
from generic_snapshot import (snapshot, project, validate, reopen, markdown,
                              presentation, geometry, display)
import research


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.b, self.c = example()
        self.s = snapshot(self.b, self.c, "Height")
        self.key = self.s["result"]["cases"][0]["id"]
        self.p = project(self.s, {self.key: dict(case=self.key, snapshot=self.s["sha256"],
                         state="Review completed", note="中文\n<script>")}, self.key)

    def test_roundtrip(self):
        self.assertEqual(self.s, snapshot(self.b, self.c, "Height"))
        self.assertEqual(reopen(canonical(self.p), self.b), (self.p, "current"))
        self.assertEqual(reopen(canonical(self.p))[1], "sources unavailable")
        self.assertEqual(reopen(canonical(self.p), example(15)[0])[1], "source mismatch")

    def test_integrity(self):
        with self.assertRaises(ValueError):
            reopen(canonical(self.p).replace("中文", "x"))
        self.s["result"]["facts"][0]["metrics"]["signed"] = "0"
        with self.assertRaises(ValueError):
            validate(self.s)

    def test_binding(self):
        self.c["rule"]["iou"] = .9
        other = snapshot(self.b, self.c, "Height")
        with self.assertRaises(ValueError):
            project(other, self.p["reviews"], self.key)
        for opts in (dict(parsing="decimal_string"), dict(units=("m","cm")),
                     dict(tolerance=dict(value=.2, unit="m")), dict(declared=False)):
            self.assertNotEqual(snapshot(*example(**opts), "Height")["sha256"], self.s["sha256"])
        with patch("generic_comparison.PARSER", "vNext"):
            self.assertEqual(reopen(canonical(self.p), self.b)[1], "stale computation")

    def test_explore(self):
        b, c = example("14", parsing="decimal_string", intervals=([(0,2),(4,6)],[(0,2)]))
        c["scopes"]["primary"] = dict(mode="filter", field="include", value="0")
        profiles = explore(b, c["mapping"], spatial_settings(b,c)[0])["profiles"]["primary"]
        field = next(x for x in profiles if x["identity"]["field"] == "survey")
        self.assertEqual(field["scoped"]["counts"]["present"], 1)
        self.assertEqual(field["declared_states"]["survey-pair"], {"present":1})
        r = snapshot(b,c,"x")["result"]
        self.assertEqual((r["summary"]["geometry_eligible"]["alkis"], r["summary"]["eligible"]["alkis"]), (2,1))
        self.assertIn("registry_execution", r["facts"][0])
        c["mapping"]["mappings"][0] = revise(c["mapping"]["mappings"][0])
        self.assertNotIn("registry_execution", snapshot(b,c,"x")["result"]["facts"][0])

    def test_competing_and_map(self):
        b,c = example(intervals=([(0,10)],[(0,10),(9.9,12)]))
        cases = snapshot(b,c,"x")["result"]["cases"]
        self.assertEqual(len(cases), 2)
        self.assertTrue(all("competing_below_threshold" in x["warnings"] for x in cases))
        geometry(b,c,cases)
        with self.assertRaises(ValueError):
            geometry(b,c,cases[:1])

    def test_nested(self):
        self.b["alkis"][0]["features"][0]["attributes"]["survey"] = [dict(x=float("nan"))]
        f = snapshot(self.b,self.c,"x")["result"]["facts"][0]
        self.assertEqual(f["observations"]["primary"]["issue"], "unsupported_nested")

    def test_export(self):
        self.assertIn("中文\n    <script>", markdown(self.p))
        self.assertIn("+0.0208 m", markdown(self.p))
        self.assertEqual(display("1/5", True), "+0.20")
        self.assertEqual(display("1/3"), "0.333333")
        self.assertEqual(presentation(self.s["result"]["facts"][0])["signed"], "+0.0208")

    def test_mixed_import_and_delivery(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from generic_workspace import LocalResearch
        with TemporaryDirectory() as folder:
            local = LocalResearch(folder)
            for role, name, layer in (("alkis","controlled-primary.geojson","Features"),
                                      ("osm","controlled-comparison.gpkg","survey_buildings")):
                path = Path(__file__).resolve().parents[1] / "fixtures" / name
                with path.open("rb") as stream:
                    token = local.stage(role, name, stream, path.stat().st_size)["token"]
                local.act("open", dict(role=role, token=token, layer=layer, crs="EPSG:25833"))
            data = local.act("explore", dict(rows=[], scopes=self.c["scopes"], rule=self.c["rule"]))
            self.assertTrue(data["map"]["features"]["osm"])
            local.current = self.s
            for kind in ("markdown", "project", "evidence"):
                result = local.act("deliver", dict(kind=kind, snapshot=self.s["sha256"],
                                   selected=self.key, reviews=self.p["reviews"]))
                with self.assertRaisesRegex(ValueError, "local only"):
                    research.request_body(result,"unused")
            local.act("dirty", {})
            with self.assertRaises(ValueError):
                local.act("deliver", dict(snapshot=self.s["sha256"]))
            with self.assertRaises(ValueError):
                local.stage("alkis","../other.geojson",None,10)

    def test_isolated(self):
        for x in (self.s,self.p,self.s["result"],self.s["result"]["metadata"]):
            with self.assertRaisesRegex(ValueError, "local only"):
                research.request_body(x,"unused")
