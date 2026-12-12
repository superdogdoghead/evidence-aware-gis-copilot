"""Local G2 facts. All computed quantities are exact rational strings."""
from fractions import Fraction
import math
import re

from engine import present_status

REGISTRY = "metric/1"
PARSER = "plain-decimal/1"
# Dimension, common unit, exact multiplier. ft is the international foot.
UNITS = {
    "m": ("length", "m", "1"), "cm": ("length", "m", "0.01"),
    "ft": ("length", "m", "0.3048"), "m²": ("area", "m²", "1"),
    "ha": ("area", "m²", "10000"), "kWh": ("energy", "kWh", "1"),
    "MWh": ("energy", "kWh", "1000"), "1": ("dimensionless", "1", "1"),
    "count": ("count", "count", "1"),
}
SIDES = ("primary", "comparison")


def observe(attrs, row, role):
    key = row[role]["field"]
    state = present_status(attrs, key)
    value = attrs.get(key)
    out = {"state": state, "raw": value, "physical": type(value).__name__}
    if type(value) not in (str, int, float, bool, type(None)):
        # Keep the location and diagnostic even for non-JSON nested members.
        return dict(out, state="invalid", raw=None, issue="unsupported_nested", field=key)
    if state != "present":
        return out
    if isinstance(value, float) and not math.isfinite(value):
        return dict(out, state="invalid", raw=str(value), issue="nonfinite")
    if any(type(x) is type(value) and value == x for x in row["missing"][role]):
        return dict(out, state="sentinel")
    if row["method"] == "numeric":
        if type(value) in (float, int):
            parsed = Fraction(str(value))
        elif (row["parsing"] == "decimal_string" and isinstance(value, str)
              and len(value) <= 256 and re.fullmatch(r"[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value)):
            parsed = Fraction(value)
        else:
            return dict(out, state="invalid", issue="numeric_syntax")
        if row["declared_type"] == "integer" and parsed.denominator != 1:
            return dict(out, state="invalid", issue="fractional_integer")
        out["parsed"] = str(parsed)
    elif type(value) not in (str, int, float, bool) or (
            row["declared_type"] == "text" and not isinstance(value, str)):
        return dict(out, state="invalid", issue="label_type")
    return out


def compatible_units(row):
    units = row["units"]
    if units["status"] not in ("same", "conversion_proposed"):
        return False
    primary, comparison = (UNITS.get(units[role]) for role in SIDES)
    if not primary or not comparison or primary[0] != comparison[0]:
        return False
    tolerance = row["tolerance"]
    return tolerance is None or UNITS.get(tolerance["unit"], (None,))[0] == primary[0]


def _metrics(row, values):
    units = row["units"]
    dimension, common, _ = UNITS[units["primary"]]
    factors = {role: UNITS[units[role]][2] for role in SIDES}
    p, c = (Fraction(values[role]["parsed"]) * Fraction(factors[role]) for role in SIDES)
    delta = c - p
    result = dict(primary=str(p), comparison=str(c), dimension=dimension, unit=common,
                  factors=factors, signed=str(delta), absolute=str(abs(delta)),
                  direction="higher" if delta > 0 else "lower" if delta < 0 else "equal",
                  relative_percent=None, denominator="abs(primary)")
    if row["tolerance"] is not None:
        tolerance = row["tolerance"]
        limit = Fraction(str(tolerance["value"])) * Fraction(UNITS[tolerance["unit"]][2])
        result.update(absolute_limit=str(limit), within_absolute=abs(delta) <= limit)
    if not p:
        result["relative_reason"] = "zero_primary"
    elif row["declaration"]["meaningful_zero"] is not True:
        result["relative_reason"] = "zero_basis_unverified"
    else:
        percent = 100 * delta / abs(p)
        result["relative_percent"] = str(percent)
        limit = row["relative_tolerance_percent"]
        if limit is not None:
            result["within_relative"] = abs(percent) <= Fraction(str(limit))
    return result


def _fact(row, pair):
    reasons = []
    if row["confirmation"] == "excluded":
        reasons.append("excluded")
    elif row["confirmation"] != "confirmed":
        reasons.append("mapping_pending")
    if pair is None:
        reasons.append("non_comparable_geometry")
    if row["method"] not in ("numeric", "exact"):
        reasons.append("unsupported_method")
    fact = {"mapping_id": row["id"], "revision": row["revision"], "reasons": reasons}
    if pair is not None and row["confirmation"] == "confirmed":
        values = {role: observe(attrs, row, role) for role, attrs in zip(SIDES, pair)}
        fact["observations"] = values
        states = {v["state"] for v in values.values()}
        if states - {"present", "invalid"}:
            reasons.append("missing")
        if "invalid" in states:
            reasons.append("invalid")
        if row["method"] == "exact" and states == {"present"}:
            a, b = (values[r]["raw"] for r in SIDES)
            fact["literal_equal"] = type(a) is type(b) and a == b
    declaration = row["declaration"]
    if row["semantic"] == "incompatible" or (declaration and declaration["compatible"] is False):
        reasons.append("incompatible_semantics")
    elif (row["semantic"] != "user_declared" or not declaration or declaration["compatible"] is not True
          or any(v is None or str(v).strip().lower() in {"unknown", "unverified", "?"}
                 for k, v in declaration.items() if k != "meaningful_zero")):
        reasons.append("compatibility_unverified")
    if row["method"] == "numeric" and not compatible_units(row):
        reasons.append("incompatible_units")
    fact["state"] = reasons[0] if reasons else "comparable"
    if not reasons:
        if row["method"] == "numeric":
            fact["metrics"] = _metrics(row, values)
            fact["registry_execution"] = dict(version=REGISTRY, authorized_by=row["revision"],
                                              operation="normalize_to_common_unit")
            fact["disagreement"] = fact["metrics"]["direction"] != "equal"
        else:
            fact["disagreement"] = not fact["literal_equal"]
    return fact
