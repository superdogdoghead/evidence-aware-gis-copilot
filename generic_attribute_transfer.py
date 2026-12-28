"""Target-centered, evidence-bound attribute transfer proposals and explicit review.

Spatial eligibility is not verified identity. No grid/statistical allocation, automatic
nearest assignment, averaging, or attribute coercion. Delivery preserves native target
geometry and attributes and adds exactly one explicitly reviewed field (null unresolved).
"""
from collections import Counter, defaultdict
from copy import deepcopy
import csv
import io

from pyproj import CRS
from generic_point_review import analyze_points, _collection, _number, _sha, _json, _csv_safe, WGS84

SCHEMA = "attribute-transfer-audit/1"
REVIEW_SCHEMA = "attribute-transfer-decisions/1"
EVIDENCE_SCHEMA = "attribute-transfer-evidence/1"
TYPES = {"numeric", "text", "category", "boolean"}
DECLARATION_KEYS = {"meaning", "spatial_object", "unit", "time", "compatible"}
RESERVED = {"geometry", "properties", "type", "id", "crs", "bbox", "coordinates", "features", "fid", "ogc_fid"}
PROPOSALS = {"proposal_unique", "proposal_agreement"}


def _declaration(value):
    if not isinstance(value, dict) or set(value) != DECLARATION_KEYS or value.get("compatible") is not True:
        raise ValueError("Explicit meaning, spatial_object, unit, time and compatible=true declaration required")
    for key in DECLARATION_KEYS - {"compatible"}:
        if not isinstance(value[key], str) or not value[key].strip():
            raise ValueError(f"Declare nonempty {key}; state not applicable explicitly if appropriate")
    return deepcopy(value)


def _field_name(value, label):
    if not isinstance(value, str) or not value.strip() or value != value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"Select one nonempty {label} without leading/trailing whitespace or control characters")
    return value


def _output_name(value, targets):
    value = _field_name(value, "output field name")
    if value.casefold() in RESERVED:
        raise ValueError(f"Output field name {value!r} is reserved")
    for f in targets["features"]:
        props = f.get("properties") if isinstance(f, dict) else None
        if isinstance(props, dict):
            for k in props:
                if isinstance(k, str) and k.casefold() == value.casefold():
                    raise ValueError(f"Output field {value!r} collides with existing target attribute {k!r} (case-insensitive)")
    return value


def _typed_value(props, field, kind):
    present = isinstance(props, dict) and field in props
    value = props[field] if present else None
    if not present or value is None or isinstance(value, str) and not value.strip():
        return present, value, "missing"
    if kind == "numeric":
        valid = _number(value) and not (type(value) is int and abs(value) > 2**53-1)
    elif kind == "boolean":
        valid = type(value) is bool
    else:
        valid = isinstance(value, str)
    return present, value, "valid" if valid else "invalid_type"


def _same_value(a, b, kind):
    # Types were strictly checked; numeric int/float are a single explicitly
    # declared numeric domain, with exact Python numeric equality, never tolerance.
    if kind == "numeric":
        return a == b
    return type(a) is type(b) and a == b


def _identity_value(props,field):
    value=props.get(field) if isinstance(props,dict) else None
    if value is None or isinstance(value,str) and not value.strip(): return value,"missing"
    if isinstance(value,str) or _number(value) and not (type(value) is int and abs(value)>2**53-1): return value,"valid"
    return value,"invalid"


def _identity_duplicates(rows,field):
    if field is None: return set()
    keys=[]
    for row in rows:
        value,status=_identity_value(row["properties"],field)
        keys.append((type(value).__name__,_json(value)) if status=="valid" else None)
    counts=Counter(key for key in keys if key is not None)
    return {i for i,key in enumerate(keys) if key is not None and counts[key]>1}


def audit_attribute_transfer(point_collection, polygon_collection, point_crs=None, polygon_crs=None,
                             radius_m=0, point_semantics=None, field=None, field_type=None,
                             declaration=None, output_field=None, source_identity_field=None, target_identity_field=None):
    """Propose candidate values per target, using strict point ownership and typed evidence."""
    field = _field_name(field, "source field")
    if field_type not in TYPES:
        raise ValueError("Field type must be numeric, text, category, or boolean (no coercion)")
    declaration = _declaration(declaration)
    if point_semantics not in ("observation", "representative"):
        raise ValueError("Only explicit observation or representative point semantics supported; statistical grid centroids are not observations")
    pc = _collection(point_collection, "Points")
    gc = _collection(polygon_collection, "Target polygons")
    output_field = _output_name(output_field, gc)
    if (source_identity_field is None)!=(target_identity_field is None):
        raise ValueError("Provide both source and target identity fields, or neither")
    identity_guard=source_identity_field is not None
    if identity_guard:
        source_identity_field=_field_name(source_identity_field,"source identity field")
        target_identity_field=_field_name(target_identity_field,"target identity field")
    p = analyze_points(pc, gc, point_crs, polygon_crs, radius_m, point_semantics)
    candidates = defaultdict(list)
    faces={face["polygon_key"]:face for face in p["polygons"]}
    dup_source_indices=_identity_duplicates(p["cases"],source_identity_field)
    dup_target_indices=_identity_duplicates(p["polygons"],target_identity_field)
    dup_source_keys={p["cases"][i]["point_key"] for i in dup_source_indices}
    dup_target_keys={p["polygons"][i]["polygon_key"] for i in dup_target_indices}
    for case in p["cases"]:
        present, value, value_status = _typed_value(case["properties"], field, field_type)
        for edge in case["candidates"]:
            relation, state = edge["relation"], case["status"]
            reasons = []
            if value_status != "valid": reasons.append(value_status)
            if case["duplicate_id"]: reasons.append("duplicate_point_id")
            if case["duplicate_geometry"]: reasons.append("duplicate_point_geometry")
            strict = state == "interior_unique" and relation == "interior" and len(case["candidates"]) == 1
            nearby = state == "nearest_candidate" and relation == "within_radius"
            identity_status="not_configured";source_identity=None;target_identity=None
            if identity_guard:
                source_identity,si=_identity_value(case["properties"],source_identity_field)
                target_identity,ti=_identity_value(faces[edge["polygon_key"]]["properties"],target_identity_field)
                if si!="valid": identity_status=si+"_source_identity"
                elif ti!="valid": identity_status=ti+"_target_identity"
                elif type(source_identity) is not type(target_identity) or source_identity!=target_identity: identity_status="identity_conflict"
                else: identity_status="identity_match"
                if identity_status!="identity_match": reasons.append(identity_status)
            source_identity_duplicate=case["point_key"] in dup_source_keys
            target_identity_duplicate=edge["polygon_key"] in dup_target_keys
            if source_identity_duplicate: reasons.append("duplicate_source_identity")
            if target_identity_duplicate: reasons.append("duplicate_target_identity")
            if not (strict or nearby):
                reasons.append("excluded_boundary_or_multiple_owner")
            candidates[edge["polygon_key"]].append({
                "point_key": case["point_key"], "source_id": case["source_id"], "point_status": state,
                "relation": relation, "distance_m": edge["distance_m"], "raw_value": deepcopy(value), "raw_value_json": _json(value),
                "value_present": present, "value_status": value_status, "source_identity":deepcopy(source_identity),
                "target_identity":deepcopy(target_identity),"source_identity_json":_json(source_identity),"target_identity_json":_json(target_identity),"identity_status":identity_status,
                "source_identity_duplicate":source_identity_duplicate,"target_identity_duplicate":target_identity_duplicate,
                "duplicate_id": case["duplicate_id"],
                "duplicate_geometry": case["duplicate_geometry"], "precision_notice": case["precision_notice"],
                "strict_direct": strict, "unowned_nearby": nearby, "eligible_direct": False,
                "eligible_nearby": False, "reasons": reasons})
    targets=[]
    for face in p["polygons"]:
        key=face["polygon_key"]
        rows=candidates[key]
        reasons=[]
        if face["status"] != "valid": reasons.append("invalid_target_geometry")
        if face["duplicate_id"]: reasons.append("duplicate_target_id")
        if face["duplicate_geometry"]: reasons.append("duplicate_target_geometry")
        target_identity,ti=(None,"not_configured") if not identity_guard else _identity_value(face["properties"],target_identity_field)
        if identity_guard and ti!="valid": reasons.append(ti+"_target_identity")
        if key in dup_target_keys: reasons.append("duplicate_target_identity")
        target_blocked=bool(reasons)
        # Even a direct row with missing/conflicting/duplicate data prevents using
        # nearby values as a shortcut around unresolved observations in this target.
        direct=[row for row in rows if row["strict_direct"]]
        for row in rows:
            if target_blocked: row["reasons"].append("target_blocked")
            if row["unowned_nearby"] and direct: row["reasons"].append("direct_evidence_exists")
            # Mixed-CRS near-boundary case is not robust enough for an automatic proposal.
            if row["precision_notice"] and row["strict_direct"]: row["reasons"].append("boundary_precision_notice")
            row["eligible_direct"]=row["strict_direct"] and not row["reasons"]
            row["eligible_nearby"]=row["unowned_nearby"] and not row["reasons"]
        eligible_nearby=[row["point_key"] for row in rows if row["eligible_nearby"]]
        proposal=None; proposal_keys=[]
        if target_blocked:
            status="blocked_target"
        elif direct:
            if not all(row["eligible_direct"] for row in direct):
                status="blocked_direct"
                reasons.extend(sorted({reason for row in direct for reason in row["reasons"]}))
            elif not all(_same_value(direct[0]["raw_value"],row["raw_value"],field_type) for row in direct[1:]):
                status="blocked_conflict"
                reasons.append("conflicting_direct_values")
            else:
                status="proposal_unique" if len(direct)==1 else "proposal_agreement"
                proposal=deepcopy(direct[0]["raw_value"])
                proposal_keys=[row["point_key"] for row in direct]
                reasons.append("unique_interior_observation" if len(direct)==1 else "all_unique_interior_values_agree")
        elif eligible_nearby:
            status="nearby_review"
            reasons.extend(["no_strict_direct_observation", "explicit_unowned_nearby_choice_required"])
        else:
            status="unresolved"
            reasons.append("no_eligible_direct_or_unowned_nearby_evidence")
        targets.append({"target_key":key,"source_id":face["source_id"],"source_geometry":deepcopy(face["source_geometry"]),
                        "geometry":deepcopy(face["geometry"]),"properties":deepcopy(face["properties"]),
                        "geometry_status":face["status"],"geometry_invalid_reason":face["invalid_reason"],
                        "duplicate_id":face["duplicate_id"],"duplicate_geometry":face["duplicate_geometry"],
                        "target_identity":deepcopy(target_identity),"target_identity_status":ti,"target_identity_duplicate":key in dup_target_keys,
                        "status":status,"proposal_value":proposal,"proposal_point_keys":proposal_keys,
                        "eligible_nearby_point_keys":eligible_nearby,"reasons":reasons,"candidates":rows,
                        "direct_count":len(direct),"eligible_direct_count":sum(row["eligible_direct"] for row in direct),
                        "nearby_count":sum(row["unowned_nearby"] for row in rows),
                        "excluded_candidate_count":sum(not (row["eligible_direct"] or row["eligible_nearby"]) for row in rows)})
    counts=Counter(row["status"] for row in targets)
    source_inputs={"point_collection":deepcopy(pc),"polygon_collection":deepcopy(gc),"point_crs":point_crs,
                   "polygon_crs":polygon_crs,"radius_m":radius_m,"point_semantics":point_semantics,
                   "field":field,"field_type":field_type,"declaration":declaration,"output_field":output_field,
                   "source_identity_field":source_identity_field,"target_identity_field":target_identity_field}
    audit={"schema":SCHEMA,"metadata":{"field":field,"field_type":field_type,"output_field":output_field,
             "declaration":declaration,"point_semantics":point_semantics,"radius_m":radius_m,
             "point_crs":p["metadata"]["point_crs"],"polygon_crs":p["metadata"]["polygon_crs"],
             "point_source_sha256":p["metadata"]["point_source_sha256"],"polygon_source_sha256":p["metadata"]["polygon_source_sha256"],
             "point_audit_sha256":p["sha256"],"source_hash_kind":"canonical_parsed_json_not_original_file_bytes","identity_guard":identity_guard,"source_identity_field":source_identity_field,
             "target_identity_field":target_identity_field,"method":"strict_unique_interior_or_explicit_unowned_nearby",
             "value_equality":"exact_declared_type_no_coercion","unresolved_output":"null"},
           "source_inputs":source_inputs,"point_audit":p,"targets":targets,
           "counts":{"targets_total":len(targets),"targets_valid_geometry":p["counts"]["polygons_valid"],
                     "points_total":p["counts"]["points_total"],"points_invalid":p["counts"]["points_invalid"],
                     "proposal_unique":counts["proposal_unique"],"proposal_agreement":counts["proposal_agreement"],
                     "blocked_direct":counts["blocked_direct"],"blocked_conflict":counts["blocked_conflict"],
                     "blocked_target":counts["blocked_target"],"nearby_review":counts["nearby_review"],
                     "unresolved":counts["unresolved"],"proposable_targets":counts["proposal_unique"]+counts["proposal_agreement"],
                     "target_candidates":sum(len(row["candidates"]) for row in targets),
                     "source_identity_duplicate_rows":len(dup_source_keys),"target_identity_duplicate_rows":len(dup_target_keys),
                     "identity_conflict_candidates":sum(c["identity_status"]=="identity_conflict" for row in targets for c in row["candidates"]),
                     "identity_mismatch_or_missing_candidates":sum(c["identity_status"] not in ("not_configured","identity_match") for row in targets for c in row["candidates"]),
                     "identity_blocked_targets":sum(any("identity" in reason for reason in row["reasons"]) for row in targets)},
           "warnings":["Spatial eligibility is not verified identity or accuracy; the declaration is user-confirmed, not independently validated.",
                       "No automatic transfer. Unique interior or exact agreement may be proposed; all targets require explicit review.",
                       ("Optional typed identity field agreement is a conservative eligibility guard, not verified entity identity; missing/mismatched or duplicated IDs block proposals." if identity_guard else "No identity fields were configured: proposals are spatial-only and do not verify identity."),
                       "Boundary/multiple-owner points and points owned by another polygon never become nearby transfer candidates.",
                       "Only unowned nearby points may be explicitly selected where no strict direct observation exists; distance does not prove identity; one nearby point may be selected for at most one target.",
                       "Missing/null/blank values, invalid types, duplicate point IDs/geometries, conflicts and boundary precision uncertainty block proposals. No category normalization, averaging or implicit type conversion.",
                       "Invalid target geometry prevents delivery of a validated native-geometry output; unresolved valid targets receive explicit null.",
                       "Statistical grid centroids and additive total allocation cannot be handled by attribute transfer."]}
    audit["sha256"]=_sha(audit)
    return audit


def _verify_audit(audit):
    if not isinstance(audit,dict) or audit.get("schema") != SCHEMA:
        raise ValueError("Unsupported attribute transfer audit")
    if audit.get("sha256") != _sha({k:v for k,v in audit.items() if k != "sha256"}):
        raise ValueError("Attribute transfer audit SHA256 mismatch")
    try:
        rebuilt=audit_attribute_transfer(**audit["source_inputs"])
    except (TypeError,KeyError) as exc:
        raise ValueError("Missing original transfer inputs; rebuild audit") from exc
    if rebuilt["sha256"] != audit["sha256"] or _json(rebuilt) != _json(audit):
        raise ValueError("Attribute transfer audit cannot be reproduced from original inputs")
    return rebuilt


def review_attribute_transfer(audit, decisions, audit_sha256):
    """Validate complete explicit decisions against a sealed and reproducible audit."""
    audit=_verify_audit(audit)
    if audit_sha256 != audit["sha256"]:
        raise ValueError("Decisions belong to a different or stale audit SHA256")
    if not isinstance(decisions,list) or len(decisions) != len(audit["targets"]):
        raise ValueError("Exactly one explicit decision per target is required")
    by_key={}
    for item in decisions:
        if not isinstance(item,dict) or not {"target_key","action"}.issubset(item) or not set(item)<= {"target_key","action","point_key","reason"}:
            raise ValueError("Invalid transfer decision fields")
        key=item["target_key"]
        if not isinstance(key,str) or key in by_key:
            raise ValueError("Duplicate or invalid target decision key")
        by_key[key]=item
    reviewed=[]
    nearby_selected={}
    for target in audit["targets"]:
        key=target["target_key"]
        if key not in by_key: raise ValueError(f"Missing target decision: {key}")
        item=by_key[key];action=item["action"];point_key=item.get("point_key");reason=item.get("reason","")
        if not isinstance(reason,str): raise ValueError(f"Decision reason must be text: {key}")
        if action=="accept_proposal":
            if target["status"] not in PROPOSALS or point_key is not None:
                raise ValueError(f"No eligible direct proposal to accept: {key}")
            value=deepcopy(target["proposal_value"]);keys=list(target["proposal_point_keys"])
        elif action=="select_nearby":
            if target["status"]!="nearby_review" or point_key not in target["eligible_nearby_point_keys"]:
                raise ValueError(f"Selected point is not an eligible unowned nearby candidate: {key}")
            if not reason.strip(): raise ValueError(f"Nearby selection requires a nonempty review reason: {key}")
            if point_key in nearby_selected:
                raise ValueError(f"Nearby point {point_key} is already selected for {nearby_selected[point_key]}; cannot assign one unowned point to multiple targets")
            nearby_selected[point_key]=key
            candidate=next(row for row in target["candidates"] if row["point_key"]==point_key)
            value=deepcopy(candidate["raw_value"]);keys=[point_key]
        elif action=="unresolved":
            if point_key is not None or not reason.strip():
                raise ValueError(f"Unresolved decision requires nonempty reason and no selected point: {key}")
            value=None;keys=[]
        else:
            raise ValueError(f"Unknown transfer decision action: {key}")
        reviewed.append({"target_key":key,"action":action,"point_key":point_key,"reason":reason,
                         "assigned_value":value,"evidence_point_keys":keys,"audit_target_status":target["status"]})
    counts=Counter(row["action"] for row in reviewed)
    review={"schema":REVIEW_SCHEMA,"audit_sha256":audit["sha256"],"decisions":reviewed,
            "counts":{"targets_total":len(reviewed),"accepted_proposal":counts["accept_proposal"],
                      "accepted_unique":sum(row["action"]=="accept_proposal" and row["audit_target_status"]=="proposal_unique" for row in reviewed),
                      "accepted_agreement":sum(row["action"]=="accept_proposal" and row["audit_target_status"]=="proposal_agreement" for row in reviewed),
                      "selected_nearby":counts["select_nearby"],"unresolved":counts["unresolved"],
                      "assigned":counts["accept_proposal"]+counts["select_nearby"]}}
    review["sha256"]=_sha(review)
    return review


def _verify_review(audit, review):
    if not isinstance(review,dict) or review.get("schema") != REVIEW_SCHEMA:
        raise ValueError("Unsupported attribute transfer decision evidence")
    if review.get("sha256") != _sha({k:v for k,v in review.items() if k!="sha256"}):
        raise ValueError("Attribute transfer decision SHA256 mismatch")
    try:
        decisions=[{k:row[k] for k in ("target_key","action","point_key","reason")} for row in review["decisions"]]
    except (KeyError,TypeError) as exc:
        raise ValueError("Malformed saved transfer decisions") from exc
    validated=review_attribute_transfer(audit,decisions,review.get("audit_sha256"))
    if _json(validated)!=_json(review): raise ValueError("Attribute transfer decision evidence cannot be reproduced")
    return validated


def _target_geojson(audit, review):
    if any(row["geometry_status"]!="valid" for row in audit["targets"]):
        invalid=next(row for row in audit["targets"] if row["geometry_status"]!="valid")
        raise ValueError(f"Cannot deliver validated native target GeoJSON with invalid geometry: {invalid['target_key']}; repair externally and rerun")
    output=deepcopy(audit["source_inputs"]["polygon_collection"])
    field=audit["metadata"]["output_field"]
    for feature,target,decision in zip(output["features"],audit["targets"],review["decisions"],strict=True):
        if target["target_key"] != decision["target_key"]: raise ValueError("Target decision closure failed")
        if feature.get("properties") is None: feature["properties"]={}
        feature["properties"][field]=deepcopy(decision["assigned_value"])
        if _json(feature["geometry"]) != _json(target["source_geometry"]): raise ValueError("Native geometry changed during delivery")
    native_crs=CRS.from_user_input(audit["metadata"]["polygon_crs"])
    # A non-RFC7946 projected native coordinate file must declare its CRS, rather than
    # silently exporting projected numbers under the default WGS84 interpretation.
    if not native_crs.equals(WGS84,ignore_axis_order=True) and output.get("crs") is None:
        output["crs"]={"type":"name","properties":{"name":native_crs.to_string()}}
    return output


def _csv(audit,review):
    fields=["audit_sha256","decision_sha256","target_key","target_source_id","audit_status","action","reason",
            "assigned_value_json","selected_evidence_point_keys_json","point_key","point_source_id","point_status","relation",
            "distance_m","raw_value_json","value_present","value_status","source_identity_json","target_identity_json","identity_status","eligible_direct","eligible_nearby","candidate_reasons_json","target_reasons_json"]
    stream=io.StringIO(newline="");writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for target,decision in zip(audit["targets"],review["decisions"],strict=True):
        for c in target["candidates"] or [{}]:
            row={"audit_sha256":audit["sha256"],"decision_sha256":review["sha256"],"target_key":target["target_key"],
                 "target_source_id":target["source_id"],"audit_status":target["status"],"action":decision["action"],
                 "reason":decision["reason"],"assigned_value_json":_json(decision["assigned_value"]),
                 "selected_evidence_point_keys_json":_json(decision["evidence_point_keys"]),"point_key":c.get("point_key"),
                 "point_source_id":c.get("source_id"),"point_status":c.get("point_status"),"relation":c.get("relation"),
                 "distance_m":c.get("distance_m"),"raw_value_json":_json(c["raw_value"]) if c else "",
                 "value_present":c.get("value_present"),"value_status":c.get("value_status"),
                 "source_identity_json":_json(c.get("source_identity")) if c else "","target_identity_json":_json(target.get("target_identity")),
                 "identity_status":c.get("identity_status"),"eligible_direct":c.get("eligible_direct"),
                 "eligible_nearby":c.get("eligible_nearby"),"candidate_reasons_json":_json(c.get("reasons",[])),
                 "target_reasons_json":_json(target["reasons"])}
            writer.writerow({k:_csv_safe(v) for k,v in row.items()})
    return stream.getvalue()


def deliver_attribute_transfer(audit, review, confirmed=False):
    """Deliver only after confirming complete decisions; never mutate source/target input."""
    if confirmed is not True: raise ValueError("Explicit delivery confirmation required")
    audit=_verify_audit(audit);review=_verify_review(audit,review)
    geojson=_target_geojson(audit,review)
    evidence={"schema":EVIDENCE_SCHEMA,"audit":audit,"review":review,"geojson_sha256":_sha(geojson)}
    evidence["sha256"]=_sha(evidence)
    return {"geojson":geojson,"evidence":evidence,"csv":_csv(audit,review),"decision_sha256":review["sha256"],
            "audit_sha256":audit["sha256"],"geojson_sha256":evidence["geojson_sha256"],"counts":review["counts"]}


def reopen_attribute_transfer(audit, evidence):
    """Validate saved evidence against a newly recomputed audit; reopen does not deliver."""
    audit=_verify_audit(audit)
    if not isinstance(evidence,dict) or evidence.get("schema")!=EVIDENCE_SCHEMA:
        raise ValueError("Unsupported saved attribute transfer evidence")
    if evidence.get("sha256")!=_sha({k:v for k,v in evidence.items() if k!="sha256"}):
        raise ValueError("Saved attribute transfer evidence SHA256 mismatch")
    if _json(evidence.get("audit"))!=_json(audit):
        raise ValueError("Saved evidence does not match current inputs and configuration")
    review=_verify_review(audit,evidence.get("review"))
    geojson=_target_geojson(audit,review)
    if evidence.get("geojson_sha256")!=_sha(geojson):
        raise ValueError("Saved target GeoJSON fingerprint does not match reproduced output")
    return {"audit":audit,"review":review,"decision_sha256":review["sha256"],"evidence_sha256":evidence["sha256"],
            "geojson_sha256":evidence["geojson_sha256"],"counts":review["counts"]}
