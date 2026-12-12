from copy import deepcopy
from fractions import Fraction
import unittest

import research
from generic_comparison import compare
from generic_example import example
from generic_foundation import explore, revise, revision
from generic_metrics import observe


def first(*args, **kwargs):
    return compare(*example(*args, **kwargs))["facts"][0]


class ComparisonTests(unittest.TestCase):
    def blocked(self, fact, state):
        self.assertEqual(fact["state"], state)
        self.assertNotIn("metrics", fact)

    def test_building(self):
        metrics = first()["metrics"]
        self.assertEqual(Fraction(metrics["comparison"]), Fraction("14.0208"))
        self.assertEqual(Fraction(metrics["signed"]), Fraction(".0208"))

    def test_canopy(self):
        metrics = first(12, 1220, ("m", "cm"), tolerance=dict(value=.2, unit="m"))["metrics"]
        self.assertEqual(metrics["signed"], "1/5")
        self.assertEqual(metrics["direction"], "higher")
        self.assertTrue(metrics["within_absolute"])
        self.assertFalse(first(12, 1220, ("m", "cm"), tolerance=dict(value=19, unit="cm"))
                         ["metrics"]["within_absolute"])

    def test_count(self):
        metrics = first(12, 9, ("count", "count"), "integer")["metrics"]
        self.assertEqual((metrics["direction"], metrics["signed"]), ("lower", "-3"))
        self.blocked(first(1.2, 1, ("count", "count"), "integer"), "invalid")

    def test_labels(self):
        fact = first("wood", "forest", (None, None), "categorical", declared=False)
        self.blocked(fact, "compatibility_unverified")
        self.assertFalse(fact["literal_equal"])
        self.assertTrue(first("001", "001", (None, None), "text")["literal_equal"])
        self.assertFalse(first("001", "1", (None, None), "text")["literal_equal"])

    def test_energy(self):
        metrics = first(0, 120, ("kWh", "kWh"))["metrics"]
        self.assertEqual(metrics["absolute"], "120")
        self.assertIsNone(metrics["relative_percent"])
        self.assertEqual(first(1000, 1, ("kWh", "MWh"))["metrics"]["direction"], "equal")
        self.assertIsNone(first(1, 2, meaningful_zero=False)["metrics"]["relative_percent"])

    def test_dimensions(self):
        for units in [("kWh", "MW"), ("kWh", "kWh/m²"), ("C", "delta_C"), ("m", "feet"),
                      ("ha", "m"), ("?", "?"), ("count", "1")]:
            self.blocked(first(units=units), "incompatible_units")
        self.assertEqual(first(1, 10000, ("ha", "m²"))["metrics"]["signed"], "0")

    def test_roles(self):
        a = first(-20, -15, ("1", "1"), relative=25)["metrics"]
        b = first(-15, -20, ("1", "1"), relative=25)["metrics"]
        self.assertEqual((a["signed"], a["relative_percent"], a["within_relative"]), ("5", "25", True))
        self.assertEqual((b["signed"], b["relative_percent"], b["within_relative"]), ("-5", "-100/3", False))

    def test_complex(self):
        single = [(0, 10)]
        multi = [(0, 9), (7, 10)]
        for left, right, kind in [(single, multi, "one_to_many"), (multi, single, "many_to_one"),
                                  (multi, multi, "ambiguous_many_to_many")]:
            result = compare(*example(intervals=(left, right)))
            self.assertEqual(result["cases"][0]["relation"], kind)
            self.assertGreater(result["intersections"][0]["iou"], .85)
            self.blocked(result["facts"][0], "non_comparable_geometry")
            self.assertIsNone(result["summary"]["overall"]["disagreement_rate"])

    def test_weak_and_boundary(self):
        result = compare(*example(intervals=([(0, 10)], [(0, 3), (9.5, 11), (10, 12)])))
        self.assertEqual(result["cases"][0]["warnings"], ["weak_overlap", "competing_below_threshold"])
        self.assertEqual(result["summary"]["relationships"]["no_candidate"], 2)
        self.assertIn("boundary_only", [p["relation"] for p in result["intersections"]])
        self.assertEqual(result["summary"]["overall"]["evaluations"], 3)
        self.assertEqual(result["summary"]["overall"]["comparable"], 1)

    def test_parsing(self):
        for value in (True, "001", "1,002", "1.2.3", "1e2"):
            self.blocked(first(value, parsing="decimal_string"), "invalid")
        self.blocked(first("14"), "invalid")
        a = first("0.1000000000000000001", "0.1", ("m", "m"), parsing="decimal_string")
        self.assertEqual(Fraction(a["metrics"]["signed"]), Fraction(-1, 10**19))
        self.assertEqual(a["observations"]["primary"]["raw"], "0.1000000000000000001")

    def test_missing(self):
        for value in (None, " ", -9999):
            self.blocked(first(value), "missing")
        fact = first(None, True)
        self.assertEqual(fact["reasons"], ["missing", "invalid"])
        _, config = example()
        row = config["mapping"]["mappings"][0]
        self.assertEqual(observe({}, row, "primary")["state"], "absent")
        for value in (float("nan"), float("inf")):
            self.assertEqual(observe({"survey": value}, row, "primary")["issue"], "nonfinite")

    def test_declarations(self):
        bundles, config = example()
        row = config["mapping"]["mappings"][0]
        for state, expected in [("pending", "mapping_pending"), ("excluded", "excluded")]:
            draft = revise(row)
            draft["confirmation"] = state
            draft["revision"] = revision(draft)
            config["mapping"]["mappings"] = [draft]
            self.blocked(compare(bundles, config)["facts"][0], expected)
        config["mapping"]["mappings"] = [row]
        row["declaration"]["definition"] = None
        row["revision"] = revision(row)
        self.blocked(compare(bundles, config)["facts"][0], "compatibility_unverified")
        row["declaration"]["compatible"] = False
        row["revision"] = revision(row)
        self.blocked(compare(bundles, config)["facts"][0], "incompatible_semantics")

    def test_binding(self):
        bundles, config = example(intervals=([(0, 10), (15, 20)], [(0, 10)]))
        result = compare(bundles, config)
        bundles["alkis"][0]["features"].reverse()
        self.assertEqual(result, compare(bundles, config))
        config["scopes"]["primary"] = dict(mode="filter", field="include", value="0")
        scoped = compare(bundles, config)
        self.assertNotEqual(scoped["binding"], result["binding"])
        self.assertEqual(scoped["summary"]["eligible"]["alkis"], 1)
        self.assertEqual(scoped["summary"]["imported"]["alkis"], 2)
        config["rule"]["iou"] = .9
        self.assertNotEqual(scoped["binding"], compare(bundles, config)["binding"])
        for patch in [dict(parsing="decimal_string"), dict(tolerance=dict(value=1, unit="m")),
                      dict(method="observe"), dict(declaration=None)]:
            stale = deepcopy(config)
            stale["mapping"]["mappings"][0].update(patch)
            with self.assertRaises(ValueError):
                compare(bundles, stale)
        row = config["mapping"]["mappings"][0]
        row["primary"]["fingerprint"] = "0"*64
        row["revision"] = revision(row)
        with self.assertRaises(ValueError):
            compare(bundles, config)

    def test_raw_and_migration(self):
        bundles, config = example("14", parsing="decimal_string")
        mapping = config["mapping"]
        row = mapping["mappings"][0]
        raw = explore(bundles, mapping)["profiles"]
        mapping["mappings"] = [revise(row)]
        pending = explore(bundles, mapping)["profiles"]
        for a, b in zip(raw["primary"], pending["primary"]):
            self.assertEqual(a["observed"], b["observed"])
        mapping["version"] = "mapping/1"
        with self.assertRaises(ValueError):
            compare(bundles, config)

    def test_isolation(self):
        result = compare(*example())
        for data in (result, result["metadata"], result["facts"][0], result["cases"][0],
                     result["summary"], result["intersections"][0], result["metadata"]["configuration"]["mapping"]):
            with self.assertRaisesRegex(ValueError, "local only"):
                research.packet(data, "energy", "", "investigation", None)
            with self.assertRaisesRegex(ValueError, "local only"):
                research.request_body(data, "unused")

    def test_denominators(self):
        bundles, config = example()
        rows = config["mapping"]["mappings"]
        rows.append(revise(rows[0], id="pending"))
        row = dict(rows[0], method="observe", id="observation")
        row["revision"] = revision(row)
        rows.append(row)
        result = compare(bundles, config)
        self.blocked(result["facts"][2], "unsupported_method")
        counts = result["summary"]["overall"]
        self.assertEqual(counts["evaluations"], sum(counts["states"].values()))
        self.assertEqual((counts["comparable"], counts["non_comparable"]), (1, 2))
        self.assertEqual(counts["disagreement_rate"], 1)
        self.assertIsNone(result["summary"]["by_mapping"]["pending"]["disagreement_rate"])
