"""G2 local polygon comparison. Public entry point: compare(bundles, config)."""
from collections import Counter
import json
import math

import engine
import matching
from generic_aoi import apply_aoi, project_aoi, validate_aoi_config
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


def spatial_summary_block(records, population, geoms, omissions, pairs, cases, spatial,
                          aoi_meta=None, boundary_crossing=None):
    comp_counts = spatial["component_counts"]
    one_to_one = comp_counts.get("one_to_one", 0)
    one_to_many = comp_counts.get("one_to_many", 0)
    many_to_one = comp_counts.get("many_to_one", 0)
    many_to_many = comp_counts.get("ambiguous_many_to_many", 0)
    candidate_components = one_to_one + one_to_many + many_to_one + many_to_many
    no_candidate_cases = sum(1 for c in cases if c["relation"] == "no_candidate")
    positive_area_pairs = spatial["pair_relation"].get("positive_area", 0)
    boundary_only_pairs = spatial["pair_relation"].get("boundary_only", 0)
    threshold_candidates = spatial["candidate_pairs"]
    layers = {}
    for role, slot in ROLES.items():
        imported = len(records[slot])
        valid_geometry = len(population[slot])
        in_scope = len(geoms[slot])
        no_candidate = spatial[slot]["no_candidate"]
        in_candidate = in_scope - no_candidate
        in_one_to_one = sum(len(c["members"][slot]) for c in cases if c["relation"] == "one_to_one")
        in_complex = sum(len(c["members"][slot]) for c in cases
                         if c["relation"] in ("one_to_many", "many_to_one", "ambiguous_many_to_many"))
        exclusions = {k: v for k, v in omissions[slot].items() if v > 0}
        layer_entry = dict(
            slot=slot,
            imported=imported,
            valid_geometry=valid_geometry,
            in_scope=in_scope,
            excluded_total=imported - in_scope,
            exclusions=exclusions,
            intersects_any=spatial[slot]["intersects_any"],
            positive_area_any=spatial[slot]["positive_area_any"],
            boundary_only_any=spatial[slot]["boundary_only_any"],
            in_candidate_components=in_candidate,
            in_one_to_one=in_one_to_one,
            in_complex_components=in_complex,
            no_candidate=no_candidate,
            threshold_correspondence_rate=(in_candidate / in_scope) if in_scope else None,
            one_to_one_rate=(in_one_to_one / in_scope) if in_scope else None,
        )
        if aoi_meta:
            layer_entry.update(
                inside_aoi=in_scope,
                outside_aoi=exclusions.get("outside_aoi", 0),
                aoi_boundary_only=exclusions.get("aoi_boundary_only", 0),
                crosses_aoi_boundary=len(boundary_crossing[slot]) if boundary_crossing else 0,
            )
        layers[role] = layer_entry
    block = dict(
        pairs=dict(
            raw_intersecting=len(pairs),
            positive_area=positive_area_pairs,
            boundary_only=boundary_only_pairs,
            threshold_candidates=threshold_candidates,
            below_threshold_positive_area=positive_area_pairs - threshold_candidates,
        ),
        components=dict(
            total_with_candidates=candidate_components,
            one_to_one=one_to_one,
            one_to_many=one_to_many,
            many_to_one=many_to_one,
            ambiguous_many_to_many=many_to_many,
            weak_overlap_one_to_one=sum(1 for c in cases if c["relation"] == "one_to_one"
                                        and "weak_overlap" in c["warnings"]),
            competing_below_threshold=sum(1 for c in cases if "competing_below_threshold" in c["warnings"]),
        ),
        cases=dict(
            total=len(cases),
            candidate_components=candidate_components,
            no_candidate_records=no_candidate_cases,
        ),
        layers=layers,
    )
    if aoi_meta:
        block["aoi"] = dict(active=True, **aoi_meta)
        block["components"]["crosses_aoi_boundary"] = sum(
            1 for c in cases if "crosses_aoi_boundary" in c["warnings"]
        )
    return block


def summarize(facts):
    counts = Counter(f["state"] for f in facts)
    n = counts["comparable"]
    differences = sum(f.get("disagreement", False) for f in facts)
    return dict(evaluations=len(facts), states=dict(counts), comparable=n, excluded=counts["excluded"],
                missing=counts["missing"], invalid=counts["invalid"],
                non_comparable=len(facts)-n-counts["excluded"]-counts["missing"]-counts["invalid"],
                disagreements=differences, disagreement_rate=differences/n if n else None)


def compare(bundles, config):
    if (not isinstance(config, dict)
            or not {"mapping", "scopes", "rule"}.issubset(config)
            or not set(config).issubset({"mapping", "scopes", "rule", "aoi"})
            or config["mapping"].get("version") != "mapping/2"):
        raise ValueError("Explicit mapping/2 and spatial configuration required")
    aoi_cfg = config.get("aoi")
    if aoi_cfg is not None:
        validate_aoi_config(aoi_cfg)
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
    aoi_meta = None
    boundary_crossing = None
    if aoi_cfg is not None:
        aoi_geom = project_aoi(aoi_cfg, crs)
        geoms, aoi_omissions, boundary_crossing = apply_aoi(geoms, aoi_geom)
        for slot in matching.ROLES:
            omissions[slot] = {**omissions[slot], **aoi_omissions[slot]}
        aoi_meta = {
            "mode": aoi_cfg["mode"],
            "source_name": aoi_cfg["source_name"],
            "crs": aoi_cfg["crs"],
            "crs_units": aoi_cfg["crs_units"],
            "admission_rule": aoi_cfg["admission_rule"],
            "sha256": aoi_cfg["sha256"],
            "area_m2": round(aoi_geom.area, 4),
        }
    cases, pairs, spatial = graph(geoms, limits)
    if boundary_crossing:
        for case in cases:
            if any(uid in boundary_crossing[slot] for slot in matching.ROLES for uid in case["members"][slot]):
                case["warnings"].append("crosses_aoi_boundary")
    metadata = dict(mode="generic_spatial", sources={s: engine.layer_identity(bundles[s]) for s in matching.ROLES},
                    roles=ROLES.copy(), algorithm=matching.VERSION, analysis_crs=crs,
                    registry=REGISTRY, unit_table={k: list(v) for k, v in UNITS.items()},
                    conversion_basis="SI scale, international foot exactly 0.3048 m, hectare 10000 square metres",
                    parser=PARSER, weak_iou_below=0.5,
                    precision="Imported values only; original numeric spelling may be lost",
                    configuration=json.loads(canonical(config)), configuration_sha256=digest(config))
    if aoi_meta is not None:
        metadata["aoi"] = aoi_meta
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
    overall = summarize(facts)
    mapping_count = len(mapping["mappings"])
    attr_status = ("not_configured" if mapping_count == 0
                   else "no_comparable_evaluations" if overall["comparable"] == 0 else "active")
    summary = dict(mode="generic_spatial", imported={s: len(records[s]) for s in records},
                   eligible={s: len(geoms[s]) for s in geoms},
                   geometry_eligible={s: len(population[s]) for s in geoms},
                   omissions=omissions, spatial=spatial,
                   spatial_summary=spatial_summary_block(
                       records, population, geoms, omissions, pairs, cases, spatial,
                       aoi_meta=aoi_meta, boundary_crossing=boundary_crossing),
                   attribute_comparison=dict(
                       status=attr_status,
                       mapping_count=mapping_count,
                       evaluations=overall["evaluations"],
                       comparable=overall["comparable"],
                       disagreements=overall["disagreements"],
                       disagreement_rate=overall["disagreement_rate"],
                   ),
                   case_count=len(cases),
                   relationships=dict(Counter(c["relation"] for c in cases)), overall=overall,
                   by_mapping={r["id"]: summarize([f for f in facts if f["mapping_id"] == r["id"]])
                               for r in mapping["mappings"]})
    return dict(mode="generic_spatial", stage="compare", metadata=metadata, binding=binding,
                cases=cases, intersections=pairs, facts=facts, summary=summary)
