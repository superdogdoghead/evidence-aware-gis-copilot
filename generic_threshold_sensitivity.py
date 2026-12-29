"""Bound, geometry-only sensitivity of candidate thresholds. No identity/accuracy claim."""
from collections import Counter, defaultdict
import csv
import io
import json

from generic_foundation import canonical, digest
from generic_comparison import spatial_settings
from generic_snapshot import require, seal, snapshot, validate
from matching import ROLES
from generic_export import sanitize_csv_cell

VERSION = "threshold-sensitivity/1"
LIMITS = {"max_features": 10000, "max_intersections": 20000, "max_alternatives": 3,
          "max_evidence_bytes": 24 * 1024 * 1024, "max_mappings": 20}
RULE_KEYS = ("min_area_m2", "iou", "larger_fraction", "smaller_fraction")
EXPLANATION = "intersection_m2 >= min_area_m2 AND (iou >= iou OR (max(left,right) >= larger_fraction AND min(left,right) >= smaller_fraction))"


def checked_rules(bundles, cfg, rules):
    require(type(rules) is list and 1 <= len(rules) <= LIMITS["max_alternatives"],
            "Choose one to three alternative threshold schemes")
    seen = {tuple(cfg["rule"][k] for k in RULE_KEYS)}
    for rule in rules:
        require(type(rule) is dict and set(rule) == set(RULE_KEYS), "Expected explicit spatial thresholds")
        spatial_settings(bundles, {**cfg, "rule": rule})
        require(rule["min_area_m2"] == cfg["rule"]["min_area_m2"],
                "Minimum intersection area stays fixed for sensitivity")
        key = tuple(rule[k] for k in RULE_KEYS)
        require(key not in seen, "Each alternative must differ from baseline and the other schemes")
        seen.add(key)
    return rules


def feature_states(result):
    states = {}
    neighbors = defaultdict(set)
    for edge in result["intersections"]:
        if edge["accepted"]:
            for slot, opposite in (("alkis", "osm"), ("osm", "alkis")):
                neighbors[(slot, edge[slot])].add(edge[opposite])
    for case in result["cases"]:
        for slot in ROLES:
            for uid in case["members"][slot]:
                key = (slot, uid)
                require(key not in states, "Duplicate imported feature key")
                states[key] = dict(relation=case["relation"],
                                   partners=sorted(neighbors[key]),
                                   competing="competing_below_threshold" in case["warnings"])
    return states


def scenario(s, label):
    r = s["result"]
    sp = r["summary"]["spatial_summary"]
    return dict(label=label, snapshot_sha256=s["sha256"],
                configuration_sha256=r["metadata"]["configuration_sha256"],
                result_sha256=digest(r), rule=r["metadata"]["configuration"]["rule"],
                edges=sp["pairs"]["threshold_candidates"], raw_intersections=sp["pairs"]["raw_intersecting"],
                positive_area=sp["pairs"]["positive_area"], boundary_only=sp["pairs"]["boundary_only"],
                components=sp["components"], no_candidate=sp["cases"]["no_candidate_records"],
                layers={role: {k: layer[k] for k in ("in_scope", "no_candidate", "in_one_to_one",
                                                     "in_complex_components")}
                        for role, layer in sp["layers"].items()},
                attribute_comparison=r["summary"]["attribute_comparison"])


def compare_thresholds(bundles, active, rules):
    validate(active)
    base_r = active["result"]
    config = base_r["metadata"]["configuration"]
    require(sum(len(b[0]["features"]) for b in bundles.values()) <= LIMITS["max_features"]
            and len(base_r["intersections"]) <= LIMITS["max_intersections"]
            and len(config["mapping"]["mappings"]) <= LIMITS["max_mappings"],
            "Sensitivity limit exceeded; use a smaller source and fewer mappings")
    checked_rules(bundles, config, rules)
    fresh = snapshot(bundles, config, active["objective"])
    require(fresh["sha256"] == active["sha256"], "Stale snapshot: rebind original sources and recompute")
    base = feature_states(base_r)
    native_ids = {(slot, f["key"]): f["source_id"] for slot, bundle in bundles.items() for f in bundle[0]["features"]}
    all_edges = {(e["alkis"], e["osm"]): e for e in base_r["intersections"]}
    body = dict(version=VERSION, baseline_sha256=active["sha256"],
                baseline_configuration=config, sources=base_r["metadata"]["sources"],
                objective=active["objective"], analysis_crs=base_r["metadata"]["analysis_crs"],
                algorithm=base_r["metadata"]["algorithm"], rule_logic=EXPLANATION,
                limitation="Candidate sensitivity only. No verified identity or accuracy; no review transfer.",
                baseline=scenario(active, "baseline"), alternatives=[])
    for index, rule in enumerate(rules, 1):
        next_s = snapshot(bundles, {**config, "rule": rule}, active["objective"])
        r = next_s["result"]
        require(r["metadata"]["analysis_crs"] == body["analysis_crs"]
                and r["metadata"]["sources"] == body["sources"], "Study population changed")
        others = feature_states(r)
        require(set(others) == set(base), "Study population changed")
        edges = {(e["alkis"], e["osm"]): e for e in r["intersections"]}
        require(set(edges) == set(all_edges), "Study intersections changed")
        # No comparison of case IDs: graph component identifiers are scenario-local.
        edge_changes = []
        counts = Counter()
        for key in sorted(edges):
            first, second = all_edges[key], edges[key]
            require({k:v for k,v in first.items() if k != "accepted"} ==
                    {k:v for k,v in second.items() if k != "accepted"}, "Geometry metrics changed")
            state = ("retained" if first["accepted"] else "neither") if first["accepted"] == second["accepted"] else (
                "added" if second["accepted"] else "removed")
            counts[state] += 1
            if state != "neither":
                edge_changes.append(dict(primary_uid=key[0], comparison_uid=key[1], primary_source_id=native_ids[("alkis",key[0])],
                                         comparison_source_id=native_ids[("osm",key[1])], status=state,
                                         baseline_accepted=first["accepted"], alternative_accepted=second["accepted"],
                                         intersection_m2=first["intersection_m2"], iou=first["iou"],
                                         primary_overlap=first["alkis_overlap_ratio"],
                                         comparison_overlap=first["osm_overlap_ratio"]))
        features = []
        transitions = Counter()
        changes = Counter()
        for (slot, uid), old in sorted(base.items()):
            new = others[(slot, uid)]
            added = sorted(set(new["partners"]) - set(old["partners"]))
            removed = sorted(set(old["partners"]) - set(new["partners"]))
            state = ("mixed" if added and removed else "added" if added else "removed" if removed else
                     "relation_changed" if old["relation"] != new["relation"] else
                     "competition_changed" if old["competing"] != new["competing"] else "unchanged")
            changes[state] += 1
            transitions[(slot, old["relation"], new["relation"])] += 1
            features.append(dict(slot=slot, uid=uid, source_id=native_ids[(slot,uid)], status=state,
                                 baseline_relation=old["relation"], alternative_relation=new["relation"],
                                 baseline_competing=old["competing"], alternative_competing=new["competing"],
                                 baseline_partners=old["partners"], alternative_partners=new["partners"],
                                 added_partners=added, removed_partners=removed))
        body["alternatives"].append(dict(**scenario(next_s, f"S{index}"), edge_counts=dict(counts),
                                         feature_counts=dict(changes), edges_diff=edge_changes, features=features,
                                         transitions=[dict(slot=k[0], before=k[1], after=k[2], count=v)
                                                      for k, v in sorted(transitions.items())]))
    report = seal(body)
    require(len(canonical(report).encode("utf8")) <= LIMITS["max_evidence_bytes"],
            "Sensitivity evidence exceeds the limit; use a smaller study area")
    return report


def reopen_report(bundles, active, report):
    require(type(report) is dict and report.get("version") == VERSION
            and report.get("baseline_sha256") == active["sha256"], "Sensitivity baseline mismatch")
    require(report.get("sha256") == digest({k:v for k,v in report.items() if k != "sha256"}),
            "Sensitivity evidence integrity check failed")
    alts = report.get("alternatives")
    require(type(alts) is list and all(type(a) is dict and "rule" in a for a in alts),
            "Invalid sensitivity schemes")
    computed = compare_thresholds(bundles, active, [a["rule"] for a in alts])
    require(canonical(computed) == canonical(report), "Sensitivity evidence differs from current computation")
    return computed


def csv_rows(report, kind):
    require(kind in ("features", "edges"), "Invalid sensitivity export")
    key = "features" if kind == "features" else "edges_diff"
    # All in-scope features; retained, added, removed candidate edges only.
    fields = (["slot", "uid", "source_id", "status", "baseline_relation", "alternative_relation",
               "baseline_competing", "alternative_competing", "baseline_partners", "alternative_partners",
               "added_partners", "removed_partners"] if kind == "features" else
              ["primary_uid", "comparison_uid", "primary_source_id", "comparison_source_id", "status", "baseline_accepted", "alternative_accepted",
               "intersection_m2", "iou", "primary_overlap", "comparison_overlap"])
    f = io.StringIO(newline="")
    writer = csv.writer(f)
    writer.writerow(["evidence_sha256", "baseline_sha256", "scenario", "scenario_sha256"] + fields)
    for alt in report["alternatives"]:
        for row in alt[key]:
            writer.writerow([report["sha256"], report["baseline_sha256"], alt["label"], alt["snapshot_sha256"]] +
                            [sanitize_csv_cell(json.dumps(row[k], ensure_ascii=False) if isinstance(row[k], (list, dict))
                                               else row[k], numeric=(k in ("intersection_m2","iou","primary_overlap","comparison_overlap"))) for k in fields])
    return f.getvalue()


def geojson_features(bundles, report, label):
    """Unclipped original valid features in WGS84; one scenario per export."""
    import engine
    from pyproj import Transformer
    from shapely import transform
    from shapely.geometry import mapping
    require(report["sources"] == {slot:engine.layer_identity(b) for slot,b in bundles.items()},
            "Sensitivity source mismatch")
    alt = next((a for a in report["alternatives"] if a["label"] == label), None)
    require(alt is not None, "Select a valid sensitivity scheme")
    transforms = {slot: Transformer.from_crs(bundle[0]["provenance"]["source_crs"],
                                            "OGC:CRS84", always_xy=True).transform
                  for slot,bundle in bundles.items()}
    features = []
    for row in alt["features"]:
        slot, uid = row["slot"], row["uid"]
        geom = transform(bundles[slot][1][uid], transforms[slot], interleaved=False)
        require(not geom.is_empty and geom.is_valid, "Invalid geographic export geometry")
        props = {k:v for k,v in row.items() if not isinstance(v, list)}
        props.update(scenario=label, evidence_sha256=report["sha256"],
                     baseline_sha256=report["baseline_sha256"], scenario_sha256=alt["snapshot_sha256"],
                     added_count=len(row["added_partners"]), removed_count=len(row["removed_partners"]))
        features.append(dict(type="Feature",id=slot+":"+uid,geometry=mapping(geom),properties=props))
    doc=dict(type="FeatureCollection",features=features)
    text = json.dumps(doc,ensure_ascii=False,allow_nan=False)
    require(len(text.encode("utf8")) <= LIMITS["max_evidence_bytes"], "Sensitivity GeoJSON exceeds export limit")
    return text
