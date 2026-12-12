"""Local Explore, operating on imported values, never original lexical tokens."""
import json
import math
import re
from collections import Counter
from datetime import date, datetime


def temporal(value):
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            date.fromisoformat(value)
            return "date"
        if re.match(r"\d{4}-\d\d-\d\dT\d\d:", value):
            datetime.fromisoformat(value)
            return "datetime"
    except ValueError:
        pass
    return None


def matches_type(value, declared):
    if declared in ("integer", "continuous"):
        return type(value) is int or (declared == "continuous" and type(value) is float)
    if declared in ("date", "datetime"):
        return isinstance(value, str) and temporal(value) == declared
    if declared == "boolean":
        return type(value) is bool
    if declared == "text":
        return isinstance(value, str)
    if declared == "identifier":
        return type(value) in (str, int)
    return True


def distribution(rows, name, sentinels, declared):
    counts = dict.fromkeys(("absent", "null", "blank", "sentinel", "invalid", "nonfinite", "present"), 0)
    physical = Counter()
    frequencies = Counter()
    numbers = []
    hints = set()
    ambiguities = set()
    for attrs in rows:
        if name not in attrs:
            counts["absent"] += 1
            continue
        value = attrs[name]
        physical[type(value).__name__] += 1
        if value is None:
            counts["null"] += 1
        elif isinstance(value, str) and not value.strip():
            counts["blank"] += 1
        elif type(value) not in (str, bool, int, float):
            counts["invalid"] += 1
        elif isinstance(value, float) and not math.isfinite(value):
            counts["nonfinite"] += 1
        elif any(type(s) is type(value) and s == value for s in sentinels):
            counts["sentinel"] += 1
        elif not matches_type(value, declared):
            counts["invalid"] += 1
        else:
            counts["present"] += 1
            frequencies[json.dumps(value, ensure_ascii=False)] += 1
            if type(value) is bool:
                hints.add("boolean")
            elif type(value) in (float, int):
                numbers.append(value)
                hints.add("integer" if type(value) is int else "continuous")
            else:
                kind = temporal(value)
                hints.add(kind or "text")
                if re.fullmatch(r"0\d+", value):
                    hints.add("identifier")
                    ambiguities.add("leading zero retained")
                elif re.fullmatch(r"[+-]?\d+(\.\d+)?", value):
                    hints.add("continuous" if "." in value else "integer")
                    ambiguities.add("numeric string retained")
                if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", value):
                    ambiguities.add("date order unresolved")
                if kind == "datetime" and datetime.fromisoformat(value).tzinfo is None:
                    ambiguities.add("timezone unknown")
    numbers.sort()
    quantiles = {}
    if numbers:
        for q in (0, 25, 50, 75, 100):
            quantiles[str(q)] = numbers[max(0, math.ceil(len(numbers)*q/100)-1)]
    ordered = sorted(frequencies.items(), key=lambda item: (-item[1], item[0]))
    observed = dict(total=len(rows), counts=counts, physical=dict(sorted(physical.items())),
                    cardinality=len(ordered), frequencies=[[json.loads(k), n] for k, n in ordered],
                    numeric=dict(count=len(numbers), nearest_rank=quantiles))
    return observed, hints, ambiguities


def profile_field(identity, rows, eligible=None, sentinels=(), declared=None):
    name = identity["field"]
    observed, hints, ambiguity = distribution(rows, name, sentinels, declared)
    reasons = {kind: "native type or lexical pattern" for kind in sorted(hints)}
    count = observed["counts"]["present"]
    distinct = observed["cardinality"]
    if count and distinct <= min(20, count - 1):
        reasons["categorical"] = "repeated low cardinality"
    if count and distinct == count and re.search(r"(^|_)(id|code)$", name.lower()):
        reasons["identifier"] = "unique with id/code suffix"
    if not count or len(hints - {"identifier"}) > 1 and not hints <= {"continuous", "integer"}:
        reasons["unknown_mixed"] = "empty or conflicting interpretations"
        ambiguity.add("unresolved")
    suffix = name.split("_")[-1]
    units = {suffix: "field suffix only"} if suffix.lower() in {"m", "cm", "ft", "ha", "km", "kwh", "mwh", "mw"} else {}
    return {"identity": identity, "declared": declared, "observed": {"imported": observed,
            "eligible": None if eligible is None else distribution(eligible, name, sentinels, declared)[0]},
            "inferred": {"candidates": reasons, "ambiguity": sorted(ambiguity), "units": units}}


def suggestions(primary, comparison):
    def normalized(field):
        return re.sub(r"[\W_]+", "", field.casefold())

    matches = []
    for left in primary:
        for right in comparison:
            key = normalized(left["identity"]["field"])
            if not key or key != normalized(right["identity"]["field"]):
                continue
            a, b = left["inferred"], right["inferred"]
            shared = sorted(set(a["candidates"]).intersection(b["candidates"]) - {"unknown_mixed"})
            if shared:
                matches.append(dict(primary=left["identity"], comparison=right["identity"],
                                    reasons=["normalized name", *shared],
                                    ambiguous=bool(a["ambiguity"] or b["ambiguity"] or len(shared) > 1),
                                    origin="suggested", confirmation="pending", semantic="unverified"))
    for role in ("primary", "comparison"):
        counts = Counter(m[role]["field"] for m in matches)
        for match in matches:
            if counts[match[role]["field"]] > 1:
                match["ambiguous"] = True
    return sorted(matches, key=lambda m: (m["primary"]["field"], m["comparison"]["field"]))
