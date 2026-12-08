import copy
import json
from pathlib import Path
import unittest

from pyproj import Transformer

from ingest import IngestError
from local_context import MAX_CONTEXT_VERTICES, context_provenance, project_context


ROOT = Path(__file__).resolve().parents[1]
LAEA = "+proj=laea +lat_0=39.5 +lon_0=116.3 +datum=WGS84 +units=m +type=crs"
EXTENT = (-1000, -1000, 1000, 1000)
POINT = [116.302, 39.501]
FEATURE = {"type": "Feature", "properties": {"highway": "residential"},
           "geometry": {"type": "LineString", "coordinates": [POINT, [116.305, 39.504]]}}


class ContextTests(unittest.TestCase):
    def context(self, feature=FEATURE, **metadata):
        return json.dumps({"type": "FeatureCollection", "features": [feature], **metadata}).encode()

    def test_alignment_and_multiline(self):
        projected = project_context(self.context(), LAEA, EXTENT)["street"][0]
        transformer = Transformer.from_crs("EPSG:4326", LAEA, always_xy=True)
        for actual, expected in zip(projected[:2], transformer.transform(*POINT)):
            self.assertAlmostEqual(actual, expected, delta=0.0051)
        multiline = copy.deepcopy(FEATURE)
        multiline["geometry"] = {"type": "MultiLineString", "coordinates": [FEATURE["geometry"]["coordinates"]]}
        self.assertEqual(project_context(self.context(multiline), LAEA, EXTENT)["street"][0], projected)

    def test_unrelated_area_legacy_crs_and_bad_coordinates(self):
        far = copy.deepcopy(FEATURE)
        far["geometry"]["coordinates"] = [[150, 20], [150.01, 20.01]]
        invalid = copy.deepcopy(FEATURE)
        invalid["geometry"]["coordinates"][0] = [0, 100]
        for raw, message in [(self.context(far), "overlap"), (self.context(crs={}), "legacy CRS"),
                             (self.context(invalid), "longitude/latitude")]:
            with self.subTest(message=message), self.assertRaisesRegex(IngestError, message):
                project_context(raw, LAEA, EXTENT)

    def test_geometry_and_vertex_limits(self):
        polygon = FEATURE | {"geometry": {"type": "Polygon", "coordinates": []}}
        over = FEATURE | {"geometry": {"type": "LineString", "coordinates": [POINT] * (MAX_CONTEXT_VERTICES + 1)}}
        with self.assertRaisesRegex(IngestError, "LineString or MultiLineString"):
            project_context(self.context(polygon), LAEA, EXTENT)
        with self.assertRaisesRegex(IngestError, "smaller"):
            project_context(self.context(over), LAEA, EXTENT)

    def test_provenance_ignores_self_labels(self):
        assert context_provenance(self.context(provenance="verified OpenStreetMap")) is None
        fixture = (ROOT / "demo/fictional-map-context.geojson").read_bytes()
        self.assertEqual(context_provenance(fixture)["kind"], "fictional")
        self.assertIsNone(context_provenance(fixture + b" "))

