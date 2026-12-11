"""Bind uploaded source files and reproducible review state to the active comparison."""
from collections import Counter
import json
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
import sqlite3

from engine import ROLES, compare, inspect_file, layer_identity, layer_info, load_layer
from diagnostics import analyze

LIMIT = 64 * 1024 * 1024
REVIEW_STATES = ("Not reviewed", "Needs investigation", "Exclude from proposed transfer", "Decision recorded")
GOALS = ("energy", "morphology", "integration", "custom")


class Workspace:
    def __init__(self, path):
        self.path = Path(path)
        self.staged = {}
        self.bundles = {}
        self.result = None
        self.revision = 0

    def stage(self, role, name, stream, size):
        if role not in ROLES or not name or Path(name).name != name or any(ord(c) < 32 or c in "/\\:" for c in name):
            raise ValueError("Choose a local file name and dataset role.")
        ext = Path(name).suffix.lower()
        if ext not in (".geojson", ".json", ".gpkg") or not 0 < size <= LIMIT:
            raise ValueError("Choose GeoJSON or GeoPackage under 64 MiB.")
        token = token_urlsafe(18)
        path = self.path / (token + ext)
        try:
            with path.open("wb") as target:
                remaining = size
                while remaining:
                    data = stream.read(min(remaining, 1024 * 1024))
                    if not data:
                        raise ValueError("The upload ended before its declared length.")
                    target.write(data)
                    remaining -= len(data)
            layers = inspect_file(path, ext)
        except (ValueError, sqlite3.Error, OSError):
            path.unlink(missing_ok=True)
            raise
        old = self.staged.pop(role, None)
        if old:
            old[1].unlink(missing_ok=True)
        self.staged[role] = (token, path, name, layers)
        return {"token": token, "name": name, "layers": layers}

    def open(self, body):
        role, token, layer, crs = (body.get(k) for k in ("role", "token", "layer", "crs"))
        if any(type(x) is not str for x in (role, token, layer, crs)) or role not in self.staged:
            raise ValueError("Choose the staged file and its layer.")
        current, path, name, layers = self.staged[role]
        if token != current or not any(row["name"] == layer and row["supported"] for row in layers):
            raise ValueError("Choose a polygon layer from the staged file.")
        candidate = load_layer(path, name, layer, crs)
        self.bundles[role] = candidate
        self.staged.pop(role)
        path.unlink()
        self.invalidate_result()
        return self.layers()

    def layers(self):
        return {s: layer_info(value) for s, value in self.bundles.items()}

    def open_example(self):
        directory = Path(__file__).resolve().parent / "fixtures"
        settings = json.loads((directory / "controlled-settings.json").read_bytes())
        files = {"alkis": ("controlled-primary.geojson", "Features"),
                 "osm": ("controlled-comparison.gpkg", "survey_buildings")}
        self.bundles = {role: load_layer(directory / name, name, layer, "EPSG:25833")
                        for role, (name, layer) in files.items()}
        self.invalidate_result()
        return {"layers": self.layers(), "settings": settings}

    def invalidate_result(self):
        self.revision += 1
        self.result = None

    def compare(self, settings, expected=None):
        candidate = analyze(compare(self.bundles, settings))
        if expected is not None and candidate["fingerprint"] != expected:
            raise ValueError("Saved comparison parameters differ. No saved case decisions were rebound.")
        self.revision += 1
        self.result = candidate
        return candidate

    def require_result(self, value):
        if not self.result or self.result["fingerprint"] != value:
            raise ValueError("Compare the current layers again before continuing.")
        return self.result

    def reopen(self, saved):
        if type(saved) is not dict or saved.get("version") != "inspector-project-1":
            raise ValueError("Choose a Spatial Data Inspector alpha project.")
        if set(self.bundles) != set(ROLES) or saved.get("sources") != {s: layer_identity(self.bundles[s]) for s in ROLES}:
            raise ValueError("Import the exact original bytes, layers, roles and CRS before reopening.")
        old = self.result
        result = self.compare(saved.get("settings"), saved.get("comparison_fingerprint", ""))
        try:
            decisions = validate_decisions(saved.get("decisions"), result)
        except ValueError:
            self.result = old
            raise
        goal = saved.get("goal", {})
        if type(goal) is not dict or goal.get("preset") not in GOALS or type(goal.get("custom")) is not str or len(goal["custom"]) > 360:
            goal = {"preset": "energy", "custom": ""}
        return {"result": public_result(result), "decisions": decisions, "goal": goal,
                "historical_ai": "Past provider output is not restored as a current recommendation."}


def validate_decisions(items, result):
    if type(items) is not dict or len(items) > len(result["cases"]):
        raise ValueError("Invalid case decision records.")
    keys = {item["key"] for item in result["cases"]}
    if any(key not in keys or type(record) is not dict or set(record) != {"status", "note"} or
           record["status"] not in REVIEW_STATES or type(record["note"]) is not str or len(record["note"]) > 500
           for key, record in items.items()):
        raise ValueError("A review decision has an unknown case, status, or note.")
    return items


def public_result(result):
    return {k: v for k, v in result.items() if k != "pairs"}


def delivery(workspace, value):
    result = workspace.require_result(value.get("fingerprint"))
    decisions = validate_decisions(value.get("decisions"), result)
    features = result["features"]

    def refs(source, keys):
        return [{"key": uid, "source_id": features[source][uid]["source_id"]} for uid in keys]

    def pair_refs(pair):
        return {**pair, "source_ids": {s: features[s][pair[s]]["source_id"] for s in ROLES}}

    cases = []
    for case in result["cases"]:
        cases.append({
            **{key: case[key] for key in ("key", "classification", "status", "edge", "signals", "attribute_checks")},
            "members": {s: refs(s, case["members"][s]) for s in ROLES},
            "pair_evidence": [pair_refs(p) for p in case["pairs"]],
            "review": decisions.get(case["key"], {"status": REVIEW_STATES[0], "note": ""}),
            "identity_verified": None,
        })
    return {"version": "inspector-delivery-1", "comparison_fingerprint": result["fingerprint"],
            "metadata": result["metadata"], "outcomes": result["outcomes"], "diagnostics": result["diagnostics"],
            "definitions": result["definitions"], "cases": cases,
            "all_intersection_pairs": [pair_refs(p) for p in result["pairs"]],
            "review_progress": dict(Counter(case["review"]["status"] for case in cases)),
            "limitation": "Candidates and recorded decisions do not establish identity, transfer eligibility or completeness."}
