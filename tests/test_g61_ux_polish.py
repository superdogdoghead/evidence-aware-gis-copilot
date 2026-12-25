import json
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import box, mapping

from generic_aoi import parse_aoi_geojson
from generic_example import example
from generic_snapshot import markdown, project, snapshot, summary_markdown
from generic_workspace import LocalResearch


def _aoi_bytes(geom):
    return json.dumps({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {"name": "study_aoi"}, "geometry": mapping(geom)}],
    }).encode("utf8")


class G61SummaryMarkdownTests(unittest.TestCase):
    def test_summary_markdown_parity_with_full_markdown_and_snapshot(self):
        bundles, config = example(12, 1220, ("m", "cm"), intervals=([(0, 10), (30, 40)], [(0, 10), (80, 90)]))
        aoi = parse_aoi_geojson(_aoi_bytes(box(9.99, 49.99, 10.02, 50.02)), "study_aoi.geojson")
        config["aoi"] = aoi

        snap = snapshot(bundles, config, "G6.1 summary markdown parity check")
        cid = snap["result"]["cases"][0]["id"]
        fact_ev_id = snap["result"]["facts"][0]["evidence_id"]
        reviews = {
            cid: {
                "case": cid,
                "state": "Review completed",
                "note": "Check edge alignment and height unit conversion.",
                "snapshot": snap["sha256"],
            }
        }
        history = [
            {
                "snapshot": "0" * 64,
                "objective": "Prior run",
                "reviews": {
                    "C0001": {
                        "case": "C0001",
                        "state": "Review completed",
                        "note": "old note",
                        "snapshot": "0" * 64,
                    }
                },
            }
        ]
        proj = project(snap, reviews, cid, history=history)
        full_md = markdown(proj)
        brief_md = summary_markdown(proj)

        self.assertIn("# Spatial research · concise review summary", brief_md)
        self.assertIn(snap["sha256"], brief_md)
        self.assertIn(snap["result"]["metadata"]["configuration_sha256"], brief_md)
        self.assertIn("study_aoi.geojson", brief_md)
        self.assertIn("iou >= 0.5", brief_md)
        self.assertIn("1:1 candidates", brief_md)
        self.assertIn("Conditionally comparable", brief_md)
        self.assertIn(cid, brief_md)
        self.assertIn("Check edge alignment and height unit conversion.", brief_md)
        self.assertIn(fact_ev_id[:12], brief_md)
        self.assertIn("Historical review archive", brief_md)
        self.assertIn("0" * 16, brief_md)

        # Core spatial counts must match the exact same snapshot numbers as full markdown
        sp = snap["result"]["summary"]["spatial_summary"]
        self.assertIn(f'`{sp["pairs"]["raw_intersecting"]}` raw', brief_md)
        self.assertIn(f'**`{sp["pairs"]["threshold_candidates"]}` threshold candidate pairs**', brief_md)
        self.assertIn(f'**`{sp["components"]["total_with_candidates"]}`**', brief_md)
        self.assertIn(f'**`{sp["cases"]["total"]}`**', brief_md)
        self.assertIn(snap["sha256"], full_md)

        # Compact summary must be strictly shorter than the full evidence markdown
        self.assertLess(len(brief_md), len(full_md))

    def test_deliver_summary_markdown_geometry_only_and_stale_snapshot_block(self):
        with TemporaryDirectory() as tmp:
            ws = LocalResearch(tmp)
            ws.act("demo", {})
            # Run geometry-only (no mappings)
            _, base_cfg = example()
            cmp_res = ws.act("compare", {
                "objective": "Geometry-only summary check",
                "rows": [],
                "scopes": base_cfg["scopes"],
                "rule": base_cfg["rule"],
            })
            snap_sha = cmp_res["project"]["snapshot"]["sha256"]
            cid = cmp_res["project"]["selected"]

            res = ws.act("deliver", {
                "kind": "summary_markdown",
                "snapshot": snap_sha,
                "reviews": {},
                "selected": cid,
            })
            self.assertEqual(res["mime"], "text/markdown")
            self.assertIn("Geometry-only mode", res["text"])
            self.assertIn("0 comparable", res["text"])
            self.assertIn(snap_sha, res["text"])

            # Mark workspace dirty -> stale snapshot must be rejected for summary_markdown
            ws.act("dirty", {})
            with self.assertRaisesRegex(ValueError, "Stale snapshot"):
                ws.act("deliver", {
                    "kind": "summary_markdown",
                    "snapshot": snap_sha,
                    "reviews": {},
                    "selected": cid,
                })


if __name__ == "__main__":
    unittest.main()
