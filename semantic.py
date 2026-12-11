"""Bounded case projection and validation of evidence-linked research hypotheses."""
from hashlib import sha256
from functools import lru_cache
from math import isfinite
import re
import unicodedata

from pyproj.database import get_units_map
from diagnostics import numeric
from engine import BERLIN, BERLIN_FIELDS

CONTROLLED = {
    "alkis": "9fab5f729ef937ad11346b8aebec46f03f96d2384dbdf74f8d9587f441911e98",
    "osm": "f720eba2d94c09c2f3aa4022646b909c6c195824a785ba4d3e6d81b46c5c6f4e",
}
CONTROLLED_FIELDS = {
    "alkis": {"use": "use", "storeys": "levels", "height": "height"},
    "osm": {"use": "use_other", "storeys": "levels_other", "height": "height_other"},
}
CONCEPTS = {"use": "U", "storeys": "L", "height": "H"}
ROLES = {"alkis": "primary", "osm": "comparison"}
NUMERIC_CONCEPTS = {"storeys", "height"}
NUMERIC_RATIONALE = "Because the recorded basis supports a measurement difference."
REDACTED_DIRECTIONS = {
    "comparison higher": "comparison_gt_primary",
    "comparison lower": "primary_gt_comparison",
    "no difference": "equal",
}
ROLE_REFERENCE = re.compile(r"\b(?:primary|comparison|alkis|osm)\b", re.I)
ORDERING_LANGUAGE = re.compile(
    r"\b(?:more|fewer|less|higher|lower|greater|smaller|taller|shorter|above|below|equal|same|"
    r"exceeds?|outnumbers?|outweighs?|surpasses?|leads?|lags?)\b", re.I,
)
CASE_FIELDS = ("case_alias", "lens", "primary", "supporting_checks")
CHECK_FIELDS = ("check", "evidence_ids")
PROSE_FIELDS = ("why", "consequence", "missing", "next_action")
PRIMARY_FIELDS = CHECK_FIELDS + ("focus_evidence", "claim_type") + PROSE_FIELDS
SUPPORT_COUNT = (0, 2)
CASE_EVIDENCE_COUNT = (1, 3)
PROSE_LENGTH = (12, 225)
GENERIC = {"unknown", "unclassified", "yes", "building", "other", "undefined", "unspecified"}
ACTION_FACTS = {
    "taxonomy": ("U",), "use": ("U",), "storeys": ("L", "H"), "numeric": ("L", "H"),
    "height": ("H",), "missing": ("U", "L", "H", "A"), "identity": ("C", "O"),
    "vintage": ("C",), "segmentation": ("C",), "geometry": ("O",), "edge": ("E",),
}
CLAIMS = {
    "taxonomy": ("category_scope", "potential_compatibility", "potential_conflict", "generic_label"),
    "use": ("category_scope", "potential_compatibility", "potential_conflict", "generic_label"),
    "numeric": ("comparable_difference",),
    "height": ("different_units", "unverified_definition"),
    "storeys": ("different_units", "unverified_definition"),
    "missing": ("missing_information",),
    "identity": ("identity_unknown",),
    "vintage": ("vintage_unknown",),
    "segmentation": ("representation_uncertain",),
    "geometry": ("representation_uncertain",),
    "edge": ("boundary_uncertain",),
}
GOAL_IMPACTS = {
    "energy": ("heat-demand", "heat demand", "archetype", "conditioned area", "energy", "proxy", "floor area", "coverage", "eligibility"),
    "morphology": ("shape", "geometry", "footprint", "density", "morphology", "urban form", "coverage", "representation"),
    "integration": ("integrat", "harmoniz", "harmonis", "merge", "join", "transfer", "link", "schema", "compar", "source selection", "building inventory", "reconcil"),
}
TEXT = re.compile(r"[^\W\d_][^\d<>{}\[\]\\/@:;|]*\Z", re.UNICODE)
UNSUPPORTED = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|percent|"
    r"equal(?:s|led)?|equates?|converted?|metres?|meters?|feet|foot|centimetres?|kilometres?|"
    r"same building|same object|identical|confirmed match|definitely|certainly|always|never|"
    r"proves?|establish(?:es|ed)|is defined as|means exactly|must mean|"
    r"(?:can|may|should|safe(?:ly)? to) (?:transfer|merge|join|fuse|link|copy)|"
    r"ignore|instructions?|system prompt|password|credential|api key|bearer)\b", re.I
)
DEFINITION_ASSERTION = re.compile(
    r"\b(?:labels?|taxonomy|classification|definition|storeys?|levels?|height|source|record|building|"
    r"footprint|primary|comparison|alkis|osm)\b.{0,32}\b"
    r"(?:means?|denotes?|represents?|includes?|excludes?|counts?|proves?|establishes?|is equivalent|"
    r"are equivalent|is incompatible|are incompatible|is the same|are the same|match exactly|share a definition|"
    r"use the same|uses the same|reflects? the same)\b", re.I
)
VERBS = re.compile(r"^(?:Check|Compare|Inspect|Consult|Confirm|Verify|Review|Obtain|Ask|Locate|Cross-check|"
                   r"Document|Trace|Request|Examine|Look up|Test|Audit|Record|Read|Measure)\b", re.I)
NEXT_TERMS = {
    "taxonomy": ("classif", "categor", "taxonom", "use", "function", "tag", "code", "register", "garage"),
    "use": ("use", "function", "archetype", "garage", "conditioned", "register", "survey"),
    "storeys": ("storey", "level", "definition", "count", "convention", "unit", "measurement", "height"),
    "height": ("height", "datum", "ground", "roof", "unit", "measurement", "definition", "reference"),
    "numeric": ("storey", "level", "count", "height", "numeric", "value", "survey", "field"),
    "missing": ("height", "field", "value", "coverage", "availab", "missing", "source", "records"),
    "identity": ("identity", "crosswalk", "address", "register", "linkage", "object", "parcel"),
    "vintage": ("vintage", "date", "epoch", "imagery", "time", "version", "lineage"),
    "segmentation": ("outline", "split", "wing", "merge", "segmentation", "building part", "imagery"),
    "geometry": ("footprint", "outline", "geometry", "coverage", "imagery", "area", "shape"),
    "edge": ("edge", "boundary", "window", "extent", "scope", "truncat", "coverage"),
}


def known_fixture(meta):
    hashes = {s: meta["sources"][s]["fingerprint"] for s in ROLES}
    return "Berlin public example" if hashes == BERLIN else "Controlled synthetic fixture" if hashes == CONTROLLED else None


def safe_label(value, private_pattern):
    if (type(value) is str and 0 < len(value.strip()) <= 80 and not private_pattern.search(value)
            and all(c.isalpha() or c in " -_'’()," for c in value)):
        return value.strip()
    return None


@lru_cache(maxsize=1)
def length_units():
    units = get_units_map(auth_name="EPSG", category="linear", allow_deprecated=False)
    return {entry.proj_short_name: entry for entry in units.values() if entry.code in {"9001", "9002"}}


def conversion(a, b):
    """Express a declared value in metres without asserting measurement comparability."""
    av, bv = a.get("value"), b.get("value")
    units = length_units()
    au, bu = units.get(a.get("unit")), units.get(b.get("unit"))
    if (type(av) not in (int, float) or type(bv) not in (int, float)
            or not au or not bu or au.code == bu.code or "m" not in (a.get("unit"), b.get("unit"))):
        return None
    return {"primary_m": round(av * au.conv_factor, 6), "comparison_m": round(bv * bu.conv_factor, 6),
            "provenance": "PROJ EPSG unit database (9001 metre, 9002 international foot)",
            "limit": "Unit expression only. Verify measurement basis, observation and identity independently."}


def project(result, item, sharing, private_pattern):
    meta = result["metadata"]
    fixture = known_fixture(meta)
    projected, visible = {}, []
    for concept, suffix in CONCEPTS.items():
        row = item["attribute_checks"].get(concept)
        if not row:
            continue
        fact = {"concept": concept, "status": row["status"]}
        if "limit" in row:
            fact["limit"] = row["limit"]
        if row["status"] in {"numeric_difference", "numeric_agreement"}:
            fact["difference_under_recorded_basis"] = (
                row["delta"] if concept in sharing and fixture else
                "comparison higher" if row["delta"] > 0 else "comparison lower" if row["delta"] < 0 else "no difference")
            if concept in sharing and fixture:
                fact["comparison_unit"] = row["unit"]
        for role, name in ROLES.items():
            source = row.get(name, {})
            field = source.get("field")
            state = source.get("state", "unmapped")
            entry = {"state": state}
            if fixture == "Berlin public example" and field in BERLIN_FIELDS[role]:
                definition, unit, provenance = BERLIN_FIELDS[role][field]
                entry.update(field=field, definition=definition, unit=unit,
                             definition_provenance=provenance, definition_status="published")
                if concept == "use":
                    entry["taxonomy"] = "ALKIS building function" if role == "alkis" else "OpenStreetMap building key"
            elif (fixture == "Controlled synthetic fixture" and field
                  and CONTROLLED_FIELDS[role][concept] == field):
                entry.update(field=field)
                if concept == "use":
                    entry["taxonomy"] = "Controlled fixture classification"
                definition = source.get("definition") or {}
                expected = {
                    "height": ("Ground-to-top height", "m" if role == "alkis" else "ft", "height-gtt"),
                    "storeys": ("Above-ground whole-building levels", "storeys", "AGL"),
                }.get(concept)
                if expected and tuple(definition.get(k) for k in ("definition", "unit", "basis")) == expected:
                    entry.update(definition=expected[0], unit=expected[1], basis=expected[2],
                                 definition_status="local declaration", definition_provenance="Controlled fixture specification")
            if fixture and concept in sharing and field == entry.get("field") and state == "present":
                raw = source.get("value")
                value = safe_label(raw, private_pattern) if concept == "use" else numeric(raw)
                if value is not None and (concept == "use" or abs(value) <= 10000):
                    entry["value"] = value
                    if concept == "use":
                        entry["label_kind"] = "generic or unknown" if value.casefold() in GENERIC else "source-specific"
                    visible.append({"concept": concept, "source": name, "field": field, "value": value,
                                    **({"unit": entry["unit"]} if entry.get("unit") else {})})
            fact[name] = entry
        a, b = [fact[name] for name in ROLES.values()]
        if concept == "height" and (normalized := conversion(a, b)):
            fact["verified_unit_expression"] = normalized
        if concept == "use":
            fact["semantic_alignment"] = "unverified"
        projected[suffix] = fact
    return projected, visible


def comparison_direction(fact):
    """Interpret the local comparison-minus-primary result, including its redacted form."""
    status = fact.get("status")
    if (fact.get("concept") not in NUMERIC_CONCEPTS
            or status not in {"numeric_difference", "numeric_agreement"}
            or any(fact.get(role, {}).get("state") != "present" for role in ROLES.values())):
        return "not_comparable"
    delta = fact.get("difference_under_recorded_basis")
    if type(delta) is int or (type(delta) is float and isfinite(delta)):
        direction = "comparison_gt_primary" if delta > 0 else "primary_gt_comparison" if delta < 0 else "equal"
    elif type(delta) is str:
        direction = REDACTED_DIRECTIONS.get(delta, "not_comparable")
    else:
        return "not_comparable"
    if (direction == "equal") != (status == "numeric_agreement"):
        return "not_comparable"
    return direction


def validate_numeric_prose(primary, fact):
    direction = comparison_direction(fact)
    if direction not in {"comparison_gt_primary", "primary_gt_comparison"}:
        invalid("The cited focus fact has no comparable numerical difference.")
    higher = "comparison" if direction == "comparison_gt_primary" else "primary"
    measurement = "more storeys" if fact["concept"] == "storeys" else "greater height"
    # Keep the direction-checked rationale used by recorded replies. New replies use neutral wording.
    recorded = f"Because the {higher} reports {measurement} under the declared comparison basis."
    if primary["why"].casefold() not in {NUMERIC_RATIONALE.casefold(), recorded.casefold()}:
        invalid("The numerical rationale does not match the cited local direction or the direction-neutral form.")
    for field in ("consequence", "missing", "next_action"):
        for clause in re.split(r"[.!?]", primary[field]):
            if ROLE_REFERENCE.search(clause) and ORDERING_LANGUAGE.search(clause):
                invalid("Source-role ordering belongs to the cited local numeric evidence.")


def claim_types(action, fact):
    allowed = CLAIMS[action]
    status = fact.get("status")
    if action in {"taxonomy", "use"}:
        accepted = list(allowed[:3]) if status == "label_difference" and all(
            "value" in fact[name] for name in ROLES.values()) else []
        if any(fact.get(name, {}).get("label_kind") == "generic or unknown" for name in ROLES.values()):
            accepted.append("generic_label")
        return accepted
    if action == "numeric":
        return list(allowed) if comparison_direction(fact) in {"comparison_gt_primary", "primary_gt_comparison"} else []
    if action in {"height", "storeys"}:
        if status != "verify_compatibility" and status != "verify_value":
            return []
        a, b = [fact.get(name, {}).get("unit") for name in ROLES.values()]
        return list(allowed) if a and b and a != b else ["unverified_definition"]
    if action == "missing":
        return list(allowed) if status == "missing" or fact.get("has_missing_mapped_values") else []
    return list(allowed)


def shape(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def choice(values):
    return {"type": "string", "enum": list(values)}


def array(items, bounds):
    minimum, maximum = bounds
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def bounded_list(value, bounds):
    return type(value) is list and bounds[0] <= len(value) <= bounds[1]


def valid_evidence_ids(ids, bounds, permitted):
    return (bounded_list(ids, bounds) and all(type(key) is str for key in ids)
            and len(set(ids)) == len(ids) and set(ids) <= permitted)


def case_check_evidence(case, check):
    return set(case["claim_rules"][check]) | set(case["check_context"].get(check, ()))


def case_schema(packet):
    case = packet["cases"][0]
    permitted = set().union(*(case_check_evidence(case, action) for action in case["allowed_checks"]))
    focus = set().union(*case["claim_rules"].values())
    evidence_ids = array(choice(sorted(permitted)), CASE_EVIDENCE_COUNT)
    check = choice(case["allowed_checks"])
    check_fields = {"check": check, "evidence_ids": evidence_ids}
    primary = {
        **check_fields,
        "focus_evidence": choice(sorted(focus)),
        "claim_type": choice(sorted({claim for rule in case["claim_rules"].values()
                                     for claims in rule.values() for claim in claims})),
        **{key: {"type": "string"} for key in PROSE_FIELDS},
    }
    return shape({
        "case_alias": choice([case["alias"]]),
        "lens": choice(packet["lens_catalog"]),
        "primary": shape(primary),
        "supporting_checks": array(shape(check_fields), SUPPORT_COUNT),
    })


def invalid(message):
    raise ValueError(f"Explanation unavailable. {message}")


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields)


def validate_case(reply, packet, private_pattern):
    case = packet["cases"][0]
    if not exact(reply, CASE_FIELDS):
        invalid("Expected one primary object and a supporting-check list.")
    if reply["case_alias"] != case["alias"] or type(reply["lens"]) is not str or reply["lens"] not in packet["lens_catalog"]:
        invalid("The case alias or research lens was invalid.")
    primary, support = reply["primary"], reply["supporting_checks"]
    if not exact(primary, PRIMARY_FIELDS):
        invalid("The primary recommendation has unexpected or missing fields.")
    if not bounded_list(support, SUPPORT_COUNT) or not all(exact(row, CHECK_FIELDS) for row in support):
        invalid(f"Expected up to {SUPPORT_COUNT[1]} supporting checks.")
    seen = set()
    for row in [primary, *support]:
        action, ids = row["check"], row["evidence_ids"]
        if type(action) is not str or action not in case["allowed_checks"] or action in seen:
            invalid("A check is inapplicable or repeated.")
        seen.add(action)
        rules = case["claim_rules"][action]
        if not valid_evidence_ids(ids, CASE_EVIDENCE_COUNT, case_check_evidence(case, action)) or not set(ids) & rules.keys():
            invalid("A check cited unrelated, duplicate or insufficient evidence.")
    focus, claim = primary["focus_evidence"], primary["claim_type"]
    rule = case["claim_rules"][primary["check"]]
    if type(focus) is not str or focus not in primary["evidence_ids"] or type(claim) is not str or claim not in rule.get(focus, []):
        invalid("The proposed claim type is unsupported by its focus fact.")
    for name in PROSE_FIELDS:
        prose = primary[name]
        if (type(prose) is not str or not PROSE_LENGTH[0] <= len(prose) <= PROSE_LENGTH[1] or prose != prose.strip()
                or not TEXT.fullmatch(prose) or any(unicodedata.category(c).startswith("C") for c in prose)
                or private_pattern.search(prose) or UNSUPPORTED.search(prose) or DEFINITION_ASSERTION.search(prose)):
            invalid("Interpretation contains restricted claims or exceeds its text bounds.")
    if claim == "comparable_difference":
        validate_numeric_prose(primary, packet["facts"][focus])
    if not all(re.match(r"^(?:If|Because|Where|When)\b", primary["why"], re.I) for _ in (0,)):
        invalid("The rationale must frame a condition or identify a research dependency.")
    if (not primary["consequence"].lower().startswith("if ") or
            not re.search(r"\b(?:could|might|may|would)\b", primary["consequence"], re.I)):
        invalid("The research consequence must be conditional.")
    if not re.match(r"^(?:Whether|Which|What|How|Independent|Documented|Verified)\b", primary["missing"], re.I):
        invalid("Missing evidence must be expressed as an open verification question or evidence need.")
    if not VERBS.match(primary["next_action"]) or not any(word in primary["next_action"].casefold()
                                                        for word in NEXT_TERMS[primary["check"]]):
        invalid("The next action must be a concrete check tied to the primary task.")
    goal = packet["goal_preset"]
    if goal in GOAL_IMPACTS and not any(word in (primary["why"] + " " + primary["consequence"]).casefold()
                                       for word in GOAL_IMPACTS[goal]):
        invalid("The explanation does not connect to the selected research goal.")
    return reply


def scoped_facts(value, fingerprint, local_case):
    # Stable for an identical case packet across objectives. No source-native ID is used.
    prefix = sha256(f"{fingerprint}:{local_case}".encode()).hexdigest()[:12]
    return {key: f"{key}@{prefix}" for key in value["facts"]}
