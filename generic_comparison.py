"""G2 local polygon comparison. Public entry point: compare(bundles, config)."""
from collections import Counter
import json
import math

import engine
import matching
from generic_foundation import ROLES, canonical, digest, serialize
from generic_metrics import PARSER, REGISTRY, UNITS, _fact


def spatial_settings(bundles, config):
    scopes = config["scopes"]
    if not isinstance(scopes, dict) or set(scopes) != set(ROLES):
        raise ValueError("Both scopes required")
    settings = {}
    for role, slot in ROLES.items():
        scope = scopes[role]
        if scope == {"mode": "all"}:
            settings[slot] = {"mode": "uncertain"}
        elif (isinstance(scope, dict) and set(scope) == {"mode", "field", "value"}
              and scope["mode"] == "filter" and isinstance(scope["value"], str)
              and scope["value"].strip() and scope["field"] in {f["name"] for f in bundles[slot][0]["fields"]}):
            settings[slot] = scope
        else:
            raise ValueError("Invalid spatial scope")
    rule = config["rule"]
    keys = ("min_area_m2", "iou", "larger_fraction", "smaller_fraction")
    if not isinstance(rule, dict) or set(rule) != set(keys):
        raise ValueError("Expected explicit spatial thresholds")
    limits = [rule[k] for k in keys]
    if (not all(type(v) in (float, int) and math.isfinite(v) for v in limits)
            or limits[0] <= 0 or not 0 <= limits[1] <= 1 or not 0 <= limits[3] <= limits[2] <= 1):
        raise ValueError("Invalid spatial thresholds")
    return settings, limits


def graph(geoms, limits):
    keys = {slot: {k: k for k in group} for slot, group in geoms.items()}
    pairs = matching.intersection_rows(*(geoms[s] for s in matching.ROLES))
    pairs.sort(key=lambda p: (p["alkis"], p["osm"]))
    groups, membership, summary = matching.evaluate(geoms, keys, pairs, limits)
    weak = set()
    competitors = set()
    for edge in pairs:
        edge["mode"] = "generic_spatial"
        edge["accepted"] = matching.passes(edge, limits)
        if edge["accepted"] and edge["iou"] < .5:
            weak.add(membership["alkis"][edge["alkis"]])
        if not edge["accepted"] and edge["intersection_m2"] > 0:
            for slot in matching.ROLES:
                competitors.add(membership[slot].get(edge[slot], slot + ":" + edge[slot]))
    for slot in matching.ROLES:
        for key in sorted(geoms[slot].keys() - membership[slot].keys()):
            members = {s: [key] if s == slot else [] for s in matching.ROLES}
            groups.append((slot + ":" + key, "no_candidate", members))
    cases = []
    for key, relation, members in groups:
        warnings = []
        if relation == "one_to_one" and key in weak:
            warnings.append("weak_overlap")
        if key in competitors:
            warnings.append("competing_below_threshold")
        cases.append(dict(mode="generic_spatial", id=key, relation=relation, members=members, warnings=warnings))
    return cases, pairs, summary


def summarize(facts):
    counts = Counter(f["state"] for f in facts)
    n = counts["comparable"]
    differences = sum(f.get("disagreement", False) for f in facts)
    return dict(evaluations=len(facts), states=dict(counts), comparable=n, excluded=counts["excluded"],
                missing=counts["missing"], invalid=counts["invalid"],
                non_comparable=len(facts)-n-counts["excluded"]-counts["missing"]-counts["invalid"],
                disagreements=differences, disagreement_rate=differences/n if n else None)


def compare(bundles, config):
    if set(config) != {"mapping", "scopes", "rule"} or config["mapping"].get("version") != "mapping/2":
        raise ValueError("Explicit mapping/2 and spatial configuration required")
    mapping = json.loads(serialize(config["mapping"], bundles))
    scopes, limits = spatial_settings(bundles, config)
    crs, window = engine.projectors(bundles, berlin=False)
    geoms, records, omissions = engine.select_geometries(
        bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False)
    population = geoms
    if any(v["mode"] == "filter" for v in scopes.values()):
        population = engine.select_geometries(
            bundles, {"scopes": {s: {"mode": "uncertain"} for s in scopes}}, crs, window,
            exclude_building_parts=False)[0]
    cases, pairs, spatial = graph(geoms, limits)
    metadata = dict(mode="generic_spatial", sources={s: engine.layer_identity(bundles[s]) for s in matching.ROLES},
                    roles=ROLES.copy(), algorithm=matching.VERSION, analysis_crs=crs,
                    registry=REGISTRY, unit_table={k: list(v) for k, v in UNITS.items()},
                    conversion_basis="SI scale, international foot exactly 0.3048 m, hectare 10000 square metres",
                    parser=PARSER, weak_iou_below=0.5,
                    precision="Imported values only; original numeric spelling may be lost",
                    configuration=json.loads(canonical(config)), configuration_sha256=digest(config))
    binding = digest(metadata)
    facts = []
    for case in cases:
        pair = None
        if case["relation"] == "one_to_one":
            pair = [records[s][case["members"][s][0]]["attributes"] for s in matching.ROLES]
        for row in mapping["mappings"]:
            fact = _fact(row, pair)
            fact.update(mode="generic_spatial", case_id=case["id"], binding=binding)
            fact["evidence_id"] = digest([case, fact])
            facts.append(fact)
    summary = dict(mode="generic_spatial", imported={s: len(records[s]) for s in records},
                   eligible={s: len(geoms[s]) for s in geoms},
                   geometry_eligible={s: len(population[s]) for s in geoms},
                   omissions=omissions, spatial=spatial, case_count=len(cases),
                   relationships=dict(Counter(c["relation"] for c in cases)), overall=summarize(facts),
                   by_mapping={r["id"]: summarize([f for f in facts if f["mapping_id"] == r["id"]])
                               for r in mapping["mappings"]})
    return dict(mode="generic_spatial", stage="compare", metadata=metadata, binding=binding,
                cases=cases, intersections=pairs, facts=facts, summary=summary)
