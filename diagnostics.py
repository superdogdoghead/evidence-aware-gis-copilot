"""Deterministic attribute evidence and transparent full-cohort triage."""
from collections import Counter
import math
import re

from engine import CONCEPTS, present, present_status
from matching import ROLES

SIGNALS = {
    "labels": "Different source labels; taxonomy alignment unverified",
    "numeric": "Comparable numeric values disagree",
    "missing": "Mapped research information is missing",
    "semantics": "Meaning or unit compatibility requires verification",
    "geometry": "Weak overlap or no candidate under the selected rule",
    "complex": "Complex candidate relationship",
    "edge": "Study-window or extent edge concern",
}
PRIORITIES = {
    "energy": ("numeric", "missing", "labels", "semantics", "complex", "geometry", "edge"),
    "morphology": ("complex", "geometry", "edge", "numeric", "semantics", "labels", "missing"),
    "integration": ("complex", "geometry", "semantics", "numeric", "labels", "edge", "missing"),
    "custom": ("complex", "geometry", "edge", "numeric", "labels", "missing", "semantics"),
}
NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


def evidence_value(result, source, uid, field):
    attrs = result["features"][source][uid]["attributes"]
    return {"field": field, "value": attrs.get(field), "state": present_status(attrs, field),
            "definition": result["definitions"][source].get(field)}


def numeric(value):
    if type(value) in (float, int) or type(value) is str and NUMBER.fullmatch(value.strip()):
        number = float(value)
        if math.isfinite(number):
            return number
    return None


def compatible(first, second):
    if not first or not second:
        return False
    return bool(first["basis"] and first["basis"].casefold() == second["basis"].casefold()
                and first["unit"] and first["unit"].casefold() == second["unit"].casefold())


def inspect_pair(result, left, right, fields):
    features = result["features"]
    sizes = [features[source][uid]["area"] for source, uid in zip(ROLES, (left, right))]
    output = {"footprint": {"concept": "Geometry-derived footprint area", "primary": sizes[0],
                            "comparison": sizes[1], "delta": sizes[1] - sizes[0], "unit": "m²",
                            "status": "shared_analysis_crs", "signals": []}}
    for key, label in CONCEPTS.items():
        names = [fields[s][key] for s in ROLES]
        if not any(names):
            output[key] = {"concept": label, "status": "unmapped", "signals": []}
            continue
        a, b = [evidence_value(result, source, uid, name) if name else {"field": "", "state": "unmapped"}
                for source, uid, name in zip(ROLES, (left, right), names)]
        row = {"concept": label, "primary": a, "comparison": b, "signals": []}
        if a["state"] != "present" or b["state"] != "present":
            row.update(status="missing", signals=["missing"])
        elif key == "use":
            different = str(a["value"]).strip() != str(b["value"]).strip()
            row.update(status="label_difference" if different else "label_agreement_unverified",
                       signals=["labels"] if different else [],
                       limit="Observed labels only. Review source taxonomies and current use.")
        elif not compatible(a["definition"], b["definition"]):
            row.update(status="verify_compatibility", signals=["semantics"],
                       limit="A numeric difference needs documented common meaning, unit and comparability basis.")
        else:
            av, bv = numeric(a["value"]), numeric(b["value"])
            delta = bv - av if av is not None and bv is not None else None
            if delta is None or not math.isfinite(delta):
                row.update(status="verify_value", signals=["semantics"],
                           limit="Only finite numbers or simple decimal strings can use the declared unit.")
            else:
                different = not math.isclose(av, bv, rel_tol=0, abs_tol=1e-9)
                row.update(status="numeric_difference" if different else "numeric_agreement",
                           delta=delta, unit=a["definition"]["unit"], signals=["numeric"] if different else [],
                           limit="Compatibility is based on the recorded declarations, with no identity claim.")
        output[key] = row
    return output


def analyze(result):
    fields = result["metadata"]["settings"]["fields"]
    tally = Counter()
    coverage = {s: {k: {"selected": name != "", "present": 0, "missing": 0} for k, name in fields[s].items()}
                for s in ROLES}
    for source in ROLES:
        for record in result["features"][source].values():
            for concept, name in fields[source].items():
                if name:
                    coverage[source][concept]["present" if present(record["attributes"].get(name)) else "missing"] += 1

    for case in result["cases"]:
        signals = set()
        if case["status"] in ("weak", "alkis-only", "osm-only"):
            signals.add("geometry")
        if case["status"] == "complex":
            signals.add("complex")
        if case["edge"]:
            signals.add("edge")
        # A complex component has multiple competing edges. Geometry verification comes first.
        if case["classification"] == "one_to_one":
            a, b = [case["members"][s][0] for s in ROLES]
            case["attribute_checks"] = inspect_pair(result, a, b, fields)
            signals.update(signal for row in case["attribute_checks"].values() for signal in row["signals"])
        else:
            case["attribute_checks"] = {}
        # Coverage cues apply to any member, including unpaired or complex cases.
        for source in ROLES:
            for uid in case["members"][source]:
                attrs = result["features"][source][uid]["attributes"]
                if any(name and not present(attrs.get(name)) for name in fields[source].values()):
                    signals.add("missing")
        case["signals"] = sorted(signals)
        tally.update(signals)
    result["diagnostics"] = {"signal_counts": {key: tally[key] for key in SIGNALS}, "field_coverage": coverage,
                             "eligible": sum(len(values) for values in result["features"].values()),
                             "evaluated_cases": len(result["cases"]), "labels": SIGNALS, "priority_orders": PRIORITIES,
                             "field_coverage_limit": "Direct attribute-to-attribute comparison uses isolated one-to-one candidates. Other cases receive coverage and geometry cues.",
                             }
    return result
