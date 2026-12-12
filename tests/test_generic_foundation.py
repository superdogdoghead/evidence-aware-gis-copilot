"""Local polygon fixtures and G1 contract checks."""
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import engine
import research
from field_profile import profile_field, suggestions
from generic_foundation import SCHEMA, explore, field_ref, review, revise, revision, serialize
from workspace import Workspace

DOMAINS = {
    "building": ("height_m", "roof_ft", "continuous", "numeric", [12.5, 14.0, -9999]),
    "forest": ("trees", "stems", "integer", "numeric", [10, 12, -9999]),
    "land": ("cover", "class", "categorical", "exact", ["wood", "wood", "grass"]),
    "energy": ("energy_kwh", "load_mw", "continuous", "numeric", [12.2, 0.0, -9999]),
}


def fixture(domain):
    left, right, kind, method, values = DOMAINS[domain]
    bundles = {}
    refs = {}
    with tempfile.TemporaryDirectory() as folder:
        for role, slot, field in (("primary", "alkis", left), ("comparison", "osm", right)):
            features = []
            for index, value in enumerate(values):
                x = 10 + index * 0.002
                ring = [[x, 50], [x + .001, 50], [x, 50.001], [x, 50]]
                attrs = {field: value, "parcel_id": f"00{index}", "active": index == 0,
                         "mixed": [1, "2", None][index], "day": "2026-01-02",
                         "instant": "2026-01-02T10:00:00Z", "uncertain": "01/02/2026"}
                if not index:
                    attrs["building:part"] = "yes"
                    attrs["private_" + role] = "local sample"
                geometry = {"type": "Polygon", "coordinates": [ring]} if index != 1 else None
                features.append(dict(type="Feature", properties=attrs, geometry=geometry))
            path = Path(folder) / (role + ".geojson")
            path.write_text(json.dumps(dict(type="FeatureCollection", features=features)), encoding="utf8")
            bundles[slot] = engine.load_layer(path, path.name, "Features")
            refs[role] = field_ref(role, bundles[slot][0], field)
    units = {"building": ("conversion_proposed", "m", "ft"),
             "energy": ("incompatible", "kWh", "MW")}.get(domain, ("not_applicable", None, None))
    mapping = revise(dict(id=domain, **refs, declared_type=kind, method=method, origin="suggested",
                          units=dict(status=units[0], primary=units[1], comparison=units[2]),
                          tolerance=None, missing=dict(policy="propagate", primary=[-9999], comparison=[]),
                          provenance=dict(actor="fixture", evidence=["synthetic schema"])))
    return bundles, dict(version="mapping/1", mode="generic_spatial", mappings=[mapping])


class FoundationTests(unittest.TestCase):
    def test_domains(self):
        Draft202012Validator.check_schema(SCHEMA)
        kinds = set()
        for domain in DOMAINS:
            bundles, config = fixture(domain)
            result = explore(bundles, config)
            encoded = serialize(config, bundles)
            self.assertEqual(serialize(json.loads(encoded), bundles), encoded)
            self.assertEqual(explore(bundles, json.loads(encoded)), result)
            for profile in result["profiles"]["primary"]:
                kinds.update(profile["inferred"]["candidates"])
                for key, total in (("imported", 3), ("eligible", 2)):
                    self.assertEqual(sum(profile["observed"][key]["counts"].values()), total)
            self.assertTrue(result["suggestions"])
            for dataset, _ in bundles.values():
                dataset["features"].reverse()
            self.assertEqual(result, explore(bundles, config))
        self.assertEqual(kinds, {"text", "identifier", "integer", "continuous", "unknown_mixed",
                                 "boolean", "date", "datetime", "categorical"})

    def test_order_and_missing(self):
        rows = [{"id": v} for v in (None, " ", -1, float("inf"), float("nan"), [], "001", False, 0)]
        rows.append({})
        def run(items):
            return profile_field({"field": "id"}, items, sentinels=[-1])
        profile = run(rows)
        self.assertEqual(profile, run(rows[::-1]))
        observed = profile["observed"]["imported"]
        self.assertEqual(observed["counts"], dict(absent=1, null=1, blank=1, sentinel=1,
                                                  nonfinite=2, invalid=1, present=3))
        self.assertEqual(observed["numeric"]["count"], 1)
        self.assertIn(["001", 1], observed["frequencies"])
        self.assertEqual(observed["cardinality"], 3)

    def test_suggestions(self):
        def column(name):
            return profile_field({"field": name}, [{name: "01/02/2026"}])
        matches = suggestions([column("land_id")], [column("LandID"), column("land-id")])
        self.assertEqual(len(matches), 2)
        self.assertTrue(all(m["ambiguous"] and m["semantic"] == "unverified" for m in matches))
        self.assertFalse(suggestions([column("a")], [column("b")]))
        self.assertEqual(column("canopy_m")["inferred"]["units"], {"m": "field suffix only"})
        self.assertEqual(column("unknown")["inferred"]["units"], {})

    def test_invalid_date(self):
        profile = profile_field({"field": "date"}, [{"date": "2025-02-29"}], declared="date")
        self.assertEqual(profile["observed"]["imported"]["counts"]["invalid"], 1)

    def test_revision(self):
        bundles, config = fixture("building")
        row = config["mappings"][0]
        confirmed = review(row, row["provenance"], confirmation="confirmed")
        self.assertEqual(confirmed["semantic"], "unverified")
        declared = review(confirmed, dict(actor="reviewer", evidence=["manual"]),
                          confirmation="confirmed", semantic="user_declared")
        serialize({**config, "mappings": [declared]}, bundles)
        changed = revise(declared, method="observe")
        self.assertNotEqual(declared["revision"], changed["revision"])
        self.assertEqual((changed["confirmation"], changed["semantic"]), ("pending", "unverified"))
        with self.assertRaises(ValueError):
            serialize({**config, "mappings": [{**declared, "method": "observe"}]}, bundles)

    def test_reject_invalid(self):
        bundles, config = fixture("land")
        row = config["mappings"][0]
        for patch in (dict(primary={**row["primary"], "role": "comparison"}),
                      dict(comparison={**row["comparison"], "fingerprint": "0"*64}),
                      dict(primary={**row["primary"], "field": "missing"}),
                      dict(method="sum"), dict(method="numeric"), dict(tolerance=dict(value=1, unit="m")),
                      dict(semantic="user_declared", confirmation="confirmed")):
            invalid = {**row, **patch}
            invalid["revision"] = revision(invalid)
            with self.assertRaises(ValueError):
                serialize({**config, "mappings": [invalid]}, bundles)
        with self.assertRaises(ValueError):
            explore(bundles, {**config, "version": "future"})

    def test_modes(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Workspace(folder)
            settings = workspace.open_example()["settings"]
            bundles = workspace.bundles
            legacy = explore(bundles, settings)
            explicit = explore(bundles, {**settings, "mode": "building_legacy"})
            self.assertEqual(legacy["fingerprint"], explicit["fingerprint"])
            self.assertEqual(len(legacy["features"]["alkis"]), 3)
            generic = explore(bundles, dict(mode="generic_spatial", version="mapping/1", mappings=[]))
            self.assertEqual(generic["profiles"]["primary"][0]["observed"]["eligible"]["total"], 4)
            self.assertNotIn("cases", generic)

    def test_local_only(self):
        bundles, config = fixture("energy")
        for data in (config, explore(bundles, config)):
            with self.assertRaisesRegex(ValueError, "local only"):
                research.packet(data, "energy", "", "investigation", None)
            with self.assertRaisesRegex(ValueError, "local only"):
                research.request_body(data, "unused")
        with self.assertRaises(ValueError):
            engine.compare(bundles, config)
