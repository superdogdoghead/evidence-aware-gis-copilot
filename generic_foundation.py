"""G1 local-only research entry point and versioned configuration."""
import hashlib
from collections import Counter
from copy import deepcopy
from generic_metrics import observe
import json
from pathlib import Path

from jsonschema import Draft202012Validator

import engine
from field_profile import profile_field, suggestions

SCHEMA = json.loads(Path(__file__).with_name("field_mapping.schema.json").read_text(encoding="utf8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def comparison_schema():
    schema = deepcopy(SCHEMA)
    schema["properties"]["version"] = {"const": "mapping/2"}
    mapping = schema["$defs"]["mapping"]
    text = {"type": ["string", "null"], "pattern": r"\S"}
    terms = dict.fromkeys(("definition", "statistical_object", "aggregation", "temporal_basis",
                           "conditions", "uncertainty"), text)
    terms["meaningful_zero"] = {"type": ["boolean", "null"]}
    terms["compatible"] = {"type": ["boolean", "null"]}
    extra = {
        "declaration": {"type": ["object", "null"], "properties": terms,
                        "required": list(terms), "additionalProperties": False},
        "parsing": {"enum": ["native", "decimal_string"]},
        "relative_tolerance_percent": {"type": ["number", "null"], "minimum": 0},
    }
    mapping["properties"].update(extra)
    mapping["required"].extend(extra)
    return schema


COMPARISON_VALIDATOR = Draft202012Validator(comparison_schema())
ROLES = {"primary": "alkis", "comparison": "osm"}
METHODS = {"continuous": "numeric", "integer": "numeric", "categorical": "exact",
           "boolean": "boolean", "date": "temporal", "datetime": "temporal",
           "text": "exact", "identifier": "identity", "unknown_mixed": "observe"}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf8")).hexdigest()


def revise(mapping, **changes):
    """Begin a new draft. Confirmation and semantic review are separate subsequent actions."""
    row = {**mapping, **changes, "confirmation": "pending", "semantic": "unverified"}
    if "declaration" in row:
        row["declaration"] = None
    row["revision"] = revision(row)
    return row


def revision(row):
    return digest({key: value for key, value in row.items() if key != "revision"})


def review(row, provenance, *, confirmation, semantic="unverified", declaration=None):
    if row["revision"] != revision(row):
        raise ValueError("Rebuild the changed draft before review")
    updated = {**row, "confirmation": confirmation, "semantic": semantic, "provenance": provenance}
    if "declaration" in row or declaration is not None:
        updated["declaration"] = declaration
    if semantic != "unverified":
        updated["origin"] = "user_defined"
    updated["revision"] = revision(updated)
    return updated


def field_ref(role, dataset, name):
    source = dataset["provenance"]
    return dict(role=role, field=name, layer=dataset["layer"], crs=source["source_crs"],
                fingerprint=source["fingerprint_sha256"])


def serialize(config, bundles):
    encoded = canonical(config)
    v2 = config.get("version") == "mapping/2"
    validator = COMPARISON_VALIDATOR if v2 else VALIDATOR
    error = next(validator.iter_errors(config), None)
    if error:
        raise ValueError(error.message)
    seen = set()
    for row in config["mappings"]:
        if row["id"] in seen or revision(row) != row["revision"]:
            raise ValueError("Duplicate mapping ID or stale revision")
        seen.add(row["id"])
        for role, slot in ROLES.items():
            dataset = bundles[slot][0]
            name = row[role]["field"]
            if (row[role] != field_ref(role, dataset, name)
                    or sum(field["name"] == name for field in dataset["fields"]) != 1):
                raise ValueError("Unknown or stale field")
        if row["method"] not in ("observe", METHODS[row["declared_type"]]):
            raise ValueError("Method incompatible with declared type")
        if row["semantic"] != "unverified" and (
                row["origin"] != "user_defined" or row["confirmation"] != "confirmed"):
            raise ValueError("Compatibility needs explicit user provenance")
        units = row["units"]
        status = units["status"]
        if status != "not_applicable" and row["declared_type"] not in ("integer", "continuous"):
            raise ValueError("Only numeric quantities accept unit declarations")
        if status in ("same", "conversion_proposed", "incompatible"):
            if not all((units[role] or "").strip() for role in ROLES):
                raise ValueError("Missing unit")
            if (status == "same") != (units["primary"] == units["comparison"]):
                raise ValueError("Inconsistent unit status")
        if status == "not_applicable" and any(units[r] is not None for r in ROLES):
            raise ValueError("Unexpected units")
        tolerance = row["tolerance"]
        if v2:
            if row["method"] != "numeric" and (tolerance is not None or
                    row["relative_tolerance_percent"] is not None or row["parsing"] != "native"):
                raise ValueError("Numeric options require numeric method")
            continue
        if tolerance is not None and (row["method"] != "numeric" or status != "same"
                                      or tolerance["unit"] != units["primary"]):
            raise ValueError("Tolerance requires matching numeric units")
    return encoded


def explore(bundles, config, selected=None):
    """Legacy accepts the historical settings. Generic takes a mapping/1 envelope."""
    if config.get("mode", "building_legacy") == "building_legacy":
        if "mappings" in config:
            raise ValueError("Generic mappings require generic_spatial mode")
        return engine.compare(bundles, config)
    encoded = serialize(config, bundles)
    crs, window = engine.projectors(bundles, berlin=False)
    scopes = {slot: {"mode": "uncertain"} for slot in ROLES.values()}
    geometries, records, omissions = engine.select_geometries(
        bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False)
    scoped = geometries if selected is None else engine.select_geometries(
        bundles, {"scopes": selected}, crs, window, exclude_building_parts=False)[0]
    profiles = {}
    for role, slot in ROLES.items():
        dataset = bundles[slot][0]
        if len(dataset["features"]) * len(dataset["fields"]) > 2_000_000:
            raise ValueError("Exact profiling exceeds two million cells per layer. Reduce scope.")
        rows = [r["attributes"] for r in records[slot].values()]
        eligible = [records[slot][key]["attributes"] for key in geometries[slot]]
        scope_rows = [records[slot][key]["attributes"] for key in scoped[slot]]
        policies = {}
        for row in config["mappings"]:
            if row["confirmation"] != "confirmed":
                continue
            field = row[role]["field"]
            policy = (row["missing"][role], row["declared_type"])
            if field in policies and canonical(policies[field]) != canonical(policy):
                raise ValueError("Conflicting profile declarations for one field")
            policies[field] = policy
        profiles[role] = []
        for field in sorted(dataset["fields"], key=lambda f: f["name"]):
            name = field["name"]
            identity = field_ref(role, dataset, name)
            profile = profile_field(identity, rows, eligible)
            profile["scoped"] = profile_field(identity, scope_rows)["observed"]["imported"]
            profile["declared_states"] = {
                row["id"]: dict(Counter(observe(attrs, row, role)["state"] for attrs in scope_rows))
                for row in config["mappings"] if row.get("parsing") and row[role]["field"] == name
                and row["confirmation"] == "confirmed"}
            if name in policies:
                interpreted = profile_field(identity, rows, eligible, *policies[name])
                profile["native_interpretation"] = interpreted["observed"]
            profiles[role].append(profile)
    return dict(mode="generic_spatial", stage="explore", profiles=profiles, omissions=omissions,
                suggestions=suggestions(profiles["primary"], profiles["comparison"]),
                configuration_sha256=hashlib.sha256(encoded.encode("utf8")).hexdigest())
