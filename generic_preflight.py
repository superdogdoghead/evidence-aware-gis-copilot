"""G5.2 AOI-aware Attribute Comparability Preflight (advisory diagnostics only, never auto-confirms)."""
from collections import Counter
import re

import engine
from field_profile import distribution, profile_field, suggestions as exact_suggestions
from generic_aoi import apply_aoi, project_aoi
from generic_comparison import spatial_settings
from generic_foundation import ROLES, digest
from generic_metrics import UNITS, compatible_units, observe

STATUS_LABELS = {
    "pending_pairing": "Pending pairing",
    "missing_field": "Missing field",
    "incompatible": "Incompatible",
    "needs_definition": "Needs definition",
    "observe_only": "Observe only",
    "conditionally_comparable": "Conditionally comparable",
}

LEXICAL_FAMILIES = (
    ("height", {"height", "roof", "canopy", "elev", "elevation", "z"}),
    ("class_use", {"class", "fclass", "classpred", "use", "landuse", "building", "type", "cover", "category"}),
    ("age_year", {"age", "year", "built", "vintage"}),
    ("area", {"area", "footprint", "floorarea"}),
    ("levels", {"level", "levels", "storey", "storeys", "story", "stories", "floor", "floors"}),
    ("energy", {"energy", "kwh", "mwh", "load", "heat", "demand"}),
)

DECLARATION_TERM_REASONS = {
    "definition": "definition_or_conditions_unverified",
    "conditions": "definition_or_conditions_unverified",
    "uncertainty": "definition_or_conditions_unverified",
    "statistical_object": "spatial_object_or_aggregation_unverified",
    "aggregation": "spatial_object_or_aggregation_unverified",
    "temporal_basis": "temporal_basis_unverified",
}


def _norm_tokens(name):
    raw = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")
    compact = raw.replace("_", "")
    tokens = set(raw.split("_")) if raw else set()
    tokens.add(compact)
    return tokens


def _family_of(name):
    tokens = _norm_tokens(name)
    for fam, vocab in LEXICAL_FAMILIES:
        if tokens & vocab:
            return fam
    return None


def _denom_stats(observed):
    total = observed["total"]
    c = observed["counts"]
    present = c["present"]
    missing = c["absent"] + c["null"] + c["blank"] + c["sentinel"]
    invalid = c["invalid"] + c["nonfinite"]
    return {
        "total": total,
        "present": present,
        "missing": missing,
        "invalid": invalid,
        "non_null_rate": (present / total) if total else None,
    }


def _field_summary(role, dataset, full_rows, scope_rows, pair_rows, field_meta):
    name = field_meta["name"]
    identity = {
        "role": role,
        "field": name,
        "layer": dataset["layer"],
        "crs": dataset["provenance"]["source_crs"],
        "fingerprint": dataset["provenance"]["fingerprint_sha256"],
    }
    prof = profile_field(identity, scope_rows)
    full_obs = distribution(full_rows, name, (), None)[0]
    scope_obs = prof["observed"]["imported"]
    one_to_one_obs = distribution(pair_rows, name, (), None)[0]

    num = scope_obs["numeric"]
    num_range = None
    if num["count"] > 0:
        q = num["nearest_rank"]
        num_range = {"min": q["0"], "median": q["50"], "max": q["100"], "count": num["count"]}

    top_categories = scope_obs["frequencies"][:5]
    return {
        "field": name,
        "source_type": field_meta.get("source_type"),
        "inferred_types": sorted(prof["inferred"]["candidates"].keys()),
        "ambiguity": prof["inferred"]["ambiguity"],
        "unit_hints": sorted(prof["inferred"]["units"].keys()),
        "denominators": {
            "full_layer": _denom_stats(full_obs),
            "in_scope": _denom_stats(scope_obs),
            "one_to_one_candidates": _denom_stats(one_to_one_obs),
        },
        "range": num_range,
        "top_categories": top_categories,
        "cardinality": scope_obs["cardinality"],
        "profile": prof,
    }


def _candidate_suggestions(primary_fields, comparison_fields):
    p_profs = [f["profile"] for f in primary_fields]
    c_profs = [f["profile"] for f in comparison_fields]
    base = exact_suggestions(p_profs, c_profs)
    seen = {(m["primary"]["field"], m["comparison"]["field"]) for m in base}
    out = []
    for m in base:
        out.append({
            "primary_field": m["primary"]["field"],
            "comparison_field": m["comparison"]["field"],
            "reasons": m["reasons"],
            "ambiguous": m["ambiguous"],
            "advisory_only": True,
            "confirmation": "pending",
            "semantic": "unverified",
            "warning": "Advisory suggestion only · name or overlap similarity never establishes semantic or taxonomy equivalence.",
        })

    # Lexical family hints (strictly advisory, never auto-confirmed, never cross-family like height <-> levels)
    for pf in primary_fields:
        pfam = _family_of(pf["field"])
        if not pfam:
            continue
        p_types = set(pf["inferred_types"]) - {"unknown_mixed"}
        for cf in comparison_fields:
            pair_key = (pf["field"], cf["field"])
            if pair_key in seen:
                continue
            cfam = _family_of(cf["field"])
            if cfam != pfam:
                continue
            c_types = set(cf["inferred_types"]) - {"unknown_mixed"}
            shared = sorted(p_types & c_types)
            if not shared:
                continue
            seen.add(pair_key)
            warn = (
                "Advisory suggestion only · taxonomy and classification granularity are unverified; literal equality is not classification accuracy."
                if pfam == "class_use"
                else "Advisory suggestion only · verify units, definition, spatial support, and temporal basis before declaring comparability."
            )
            out.append({
                "primary_field": pf["field"],
                "comparison_field": cf["field"],
                "reasons": [f"lexical family ({pfam})", *shared],
                "ambiguous": True,
                "advisory_only": True,
                "confirmation": "pending",
                "semantic": "unverified",
                "warning": warn,
            })

    return sorted(out, key=lambda x: (x["primary_field"], x["comparison_field"]))


def _diagnose_numeric_units(row):
    """Return (unit_conversion, unit_unknown, unit_incompatible, reasons, needed)."""
    units = row["units"]
    if compatible_units(row):
        p_u, c_u = units["primary"], units["comparison"]
        dim, common, p_fac = UNITS[p_u]
        _, _, c_fac = UNITS[c_u]
        conv = (
            f"{p_u} == {c_u} ({dim})" if p_u == c_u
            else f"Controlled registry: {p_u} (×{p_fac}) & {c_u} (×{c_fac}) → {common} ({dim})"
        )
        return conv, False, False, [], []
    if units["status"] == "unknown" or not units["primary"] or not units["comparison"]:
        return (
            None, True, False, ["unit_unknown"],
            ["Confirm explicit units for both sides from the controlled registry (m, cm, ft, m², ha, kWh, MWh, count, 1)."],
        )
    p_u, c_u = units["primary"], units["comparison"]
    if p_u not in UNITS or c_u not in UNITS:
        return (
            None, False, True, ["unit_not_in_registry"],
            [f"Unit ({p_u} / {c_u}) is outside the controlled metric/1 unit registry."],
        )
    if UNITS[p_u][0] != UNITS[c_u][0]:
        return (
            None, False, True, ["unit_dimension_mismatch"],
            [f"Incompatible dimensions: {p_u} ({UNITS[p_u][0]}) vs {c_u} ({UNITS[c_u][0]})."],
        )
    tol = row.get("tolerance")
    if tol is not None:
        t_u = tol.get("unit")
        if t_u not in UNITS:
            return (
                None, False, True, ["tolerance_unit_not_in_registry"],
                [f"Primary ({p_u}) and comparison ({c_u}) units are compatible ({UNITS[p_u][0]}), "
                 f"but tolerance unit '{t_u}' is outside the controlled metric/1 unit registry."],
            )
        if UNITS[t_u][0] != UNITS[p_u][0]:
            return (
                None, False, True, ["tolerance_dimension_mismatch"],
                [f"Primary ({p_u}) and comparison ({c_u}) units are compatible ({UNITS[p_u][0]}), "
                 f"but tolerance unit {t_u} ({UNITS[t_u][0]}) has an incompatible dimension."],
            )
    return (
        None, False, True, ["unit_dimension_mismatch"],
        [f"Unit status '{units['status']}' is incompatible for {p_u} vs {c_u}."],
    )


def _evaluate_mapping_row(row, one_to_one_pairs, p_field_map, c_field_map):
    p_name = row["primary"]["field"]
    c_name = row["comparison"]["field"]
    pf = p_field_map.get(p_name)
    cf = c_field_map.get(c_name)
    total_1to1 = len(one_to_one_pairs)

    reasons = []
    needed = []

    if pf is None or cf is None:
        reasons.append("no_corresponding_field")
        needed.append("Select existing fields on both primary and comparison layers.")
        return {
            "mapping_id": row["id"],
            "primary_field": p_name,
            "comparison_field": c_name,
            "declared_type": row["declared_type"],
            "method": row["method"],
            "confirmation": row["confirmation"],
            "status": "missing_field",
            "status_label": STATUS_LABELS["missing_field"],
            "reasons": reasons,
            "needed_evidence": needed,
            "total_1to1_candidates": total_1to1,
            "expected_evaluable_1to1": 0,
            "potential_present_1to1": 0,
            "expected_missing_1to1": 0,
            "expected_invalid_1to1": 0,
            "expected_missing_and_invalid_overlap_1to1": 0,
            "unit_conversion": None,
            "disclaimer": "Cannot evaluate without existing fields on both sides.",
        }

    # Evaluate exact 1:1 observations using generic_metrics.observe (deterministic parity with compare())
    evaluable = 0
    missing_n = 0
    invalid_n = 0
    both_missing_and_invalid = 0
    mixed_numeric_hint = False
    for p_attrs, c_attrs in one_to_one_pairs:
        po = observe(p_attrs, row, "primary")
        co = observe(c_attrs, row, "comparison")
        states = {po["state"], co["state"]}
        if states == {"present"}:
            evaluable += 1
        else:
            has_miss = bool(states - {"present", "invalid"})
            has_inv = "invalid" in states
            if has_miss:
                missing_n += 1
            if has_inv:
                invalid_n += 1
            if has_miss and has_inv:
                both_missing_and_invalid += 1
            if has_inv and (
                row["method"] == "numeric" and row.get("parsing") == "native"
                and (po.get("issue") == "numeric_syntax" or co.get("issue") == "numeric_syntax")
            ):
                mixed_numeric_hint = True

    # Inspect confirmation, method, units, types, and declaration terms
    unit_conversion = None
    unit_incompatible = False
    unit_unknown = False
    if row["method"] == "numeric":
        unit_conversion, unit_unknown, unit_incompatible, u_reasons, u_needed = _diagnose_numeric_units(row)
        reasons.extend(u_reasons)
        needed.extend(u_needed)

    if mixed_numeric_hint:
        reasons.append("mixed_numeric_strings")
        needed.append("Numeric strings detected under native parsing; consider decimal_string parsing after verifying format.")

    if row["method"] == "numeric" and total_1to1 > 0 and evaluable == 0 and invalid_n > 0:
        reasons.append("type_mismatch")
        needed.append("Observed values in 1:1 candidates do not match the declared numeric type.")

    if total_1to1 > 0 and evaluable == 0 and missing_n == total_1to1:
        reasons.append("all_missing_in_1to1")
        needed.append("All 1:1 candidates have missing/null/sentinel values on at least one side within the current AOI/scope.")

    if both_missing_and_invalid > 0:
        needed.append(
            f"{both_missing_and_invalid} 1:1 candidate(s) have missing on one side and invalid on the other "
            "(counts overlap between missing and invalid)."
        )

    if total_1to1 == 0:
        reasons.append("zero_one_to_one_candidates")
        needed.append("Zero isolated 1:1 spatial candidates in the current AOI/scope.")

    # Declaration & taxonomy checks
    decl = row.get("declaration")
    semantic_incompatible = row["semantic"] == "incompatible" or (decl and decl.get("compatible") is False)
    if semantic_incompatible:
        reasons.append("semantic_incompatible")
        needed.append("Declared semantically incompatible; excluded from conditional comparison.")
    else:
        missing_terms = []
        for term in ("definition", "statistical_object", "aggregation", "temporal_basis", "conditions", "uncertainty"):
            val = decl.get(term) if isinstance(decl, dict) else None
            if val is None or str(val).strip().lower() in {"", "unknown", "unverified", "?"}:
                missing_terms.append(term)
                code = DECLARATION_TERM_REASONS[term]
                if code not in reasons:
                    reasons.append(code)
        unverified_decl = (not decl or decl.get("compatible") is not True
                           or row["semantic"] != "user_declared" or bool(missing_terms))
        if unverified_decl:
            if row["declared_type"] in ("categorical", "text"):
                if "taxonomy_unverified" not in reasons:
                    reasons.append("taxonomy_unverified")
                needed.append("Taxonomy/classification equivalence is unverified; literal equality is not classification accuracy.")
            if missing_terms:
                needed.append("Complete user declaration terms: " + ", ".join(missing_terms) + ", and explicit compatibility confirmation.")
            else:
                if "definition_or_conditions_unverified" not in reasons:
                    reasons.append("definition_or_conditions_unverified")
                needed.append("Explicit user compatibility declaration is required.")

    if row["confirmation"] == "excluded":
        reasons.insert(0, "mapping_excluded")
    elif row["confirmation"] != "confirmed":
        reasons.insert(0, "mapping_pending")
        needed.insert(0, "Confirm the field pairing draft before formal comparison.")

    if row["method"] not in ("numeric", "exact"):
        reasons.append("observe_method_only")
        needed.append(f"Method '{row['method']}' is observe-only in this release.")

    # Classify into the 6 explicit pre-comparison statuses
    if row["confirmation"] == "excluded" or semantic_incompatible or unit_incompatible or "type_mismatch" in reasons:
        status = "incompatible"
    elif "all_missing_in_1to1" in reasons:
        status = "missing_field"
    elif row["confirmation"] != "confirmed":
        status = "pending_pairing"
    elif row["method"] not in ("numeric", "exact") or total_1to1 == 0:
        status = "observe_only"
    elif unit_unknown or any(r in reasons for r in (
        "definition_or_conditions_unverified", "spatial_object_or_aggregation_unverified",
        "temporal_basis_unverified", "taxonomy_unverified",
    )):
        status = "needs_definition"
    elif evaluable > 0:
        status = "conditionally_comparable"
    else:
        status = "observe_only"

    disclaimer = (
        "Conditionally comparable under user declarations only; does not confirm real-world entity identity."
        if status == "conditionally_comparable"
        else "Not conditionally comparable yet; 0 comparable evaluations until evidence requirements are met."
    )
    return {
        "mapping_id": row["id"],
        "primary_field": p_name,
        "comparison_field": c_name,
        "declared_type": row["declared_type"],
        "method": row["method"],
        "confirmation": row["confirmation"],
        "status": status,
        "status_label": STATUS_LABELS[status],
        "reasons": reasons,
        "needed_evidence": needed,
        "total_1to1_candidates": total_1to1,
        "expected_evaluable_1to1": evaluable if status == "conditionally_comparable" else 0,
        "potential_present_1to1": evaluable,
        "expected_missing_1to1": missing_n,
        "expected_invalid_1to1": invalid_n,
        "expected_missing_and_invalid_overlap_1to1": both_missing_and_invalid,
        "unit_conversion": unit_conversion,
        "disclaimer": disclaimer,
    }


def preflight_report(bundles, config, result):
    """Build AOI-aware Attribute Comparability Preflight bound to the active snapshot & configuration."""
    meta = result["metadata"]
    if digest(config) != meta["configuration_sha256"]:
        raise ValueError("Stale snapshot: configuration does not match active snapshot")
    crs = meta["analysis_crs"]
    scopes = spatial_settings(bundles, config)[0]
    geoms, records, _ = engine.select_geometries(
        bundles, {"scopes": scopes}, crs, None, exclude_building_parts=False
    )
    aoi_cfg = config.get("aoi")
    if aoi_cfg is not None:
        aoi_geom = project_aoi(aoi_cfg, crs)
        geoms, _, _ = apply_aoi(geoms, aoi_geom)

    one_to_one_cases = [c for c in result["cases"] if c["relation"] == "one_to_one"]
    one_to_one_uids = {
        slot: [c["members"][slot][0] for c in one_to_one_cases]
        for slot in ("alkis", "osm")
    }
    one_to_one_pairs = [
        (
            records["alkis"][c["members"]["alkis"][0]]["attributes"],
            records["osm"][c["members"]["osm"][0]]["attributes"],
        )
        for c in one_to_one_cases
    ]

    fields = {}
    denominators = {}
    for role, slot in ROLES.items():
        ds = bundles[slot][0]
        full_rows = [r["attributes"] for r in records[slot].values()]
        scope_rows = [records[slot][uid]["attributes"] for uid in geoms[slot]]
        pair_rows = [records[slot][uid]["attributes"] for uid in one_to_one_uids[slot]]
        denominators[role] = {
            "full_layer": len(full_rows),
            "in_scope": len(scope_rows),
            "one_to_one_candidates": len(pair_rows),
        }
        fields[role] = [
            _field_summary(role, ds, full_rows, scope_rows, pair_rows, f)
            for f in sorted(ds["fields"], key=lambda x: x["name"])
        ]

    sugg = _candidate_suggestions(fields["primary"], fields["comparison"])
    mapped_pairs = config["mapping"]["mappings"]

    # Mark counterpart presence on each field
    referenced = {
        "primary": {m["primary"]["field"] for m in mapped_pairs} | {s["primary_field"] for s in sugg},
        "comparison": {m["comparison"]["field"] for m in mapped_pairs} | {s["comparison_field"] for s in sugg},
    }
    for role in ("primary", "comparison"):
        for f in fields[role]:
            f.pop("profile", None)
            f["has_candidate_counterpart"] = f["field"] in referenced[role]
            f["unpaired_reason"] = None if f["has_candidate_counterpart"] else "no_corresponding_field"

    p_map = {f["field"]: f for f in fields["primary"]}
    c_map = {f["field"]: f for f in fields["comparison"]}
    readiness = [
        _evaluate_mapping_row(row, one_to_one_pairs, p_map, c_map)
        for row in mapped_pairs
    ]

    status_counts = dict(Counter(r["status"] for r in readiness))
    cond_rows = [r for r in readiness if r["status"] == "conditionally_comparable"]
    expected_comparable = sum(r["expected_evaluable_1to1"] for r in cond_rows)

    aoi_sha = aoi_cfg["sha256"] if aoi_cfg else None
    binding_payload = {
        "snapshot_binding": result["binding"],
        "configuration_sha256": meta["configuration_sha256"],
        "aoi_sha256": aoi_sha,
    }
    return {
        "mode": "generic_spatial",
        "version": "preflight/1",
        "binding": digest(binding_payload),
        "snapshot_binding": result["binding"],
        "configuration_sha256": meta["configuration_sha256"],
        "aoi_sha256": aoi_sha,
        "study_area": meta["aoi"]["source_name"] if meta.get("aoi") else "All sources",
        "denominators": denominators,
        "fields": fields,
        "suggestions": sugg,
        "readiness": readiness,
        "summary": {
            "configured_mappings": len(mapped_pairs),
            "conditionally_comparable_mappings": len(cond_rows),
            "expected_comparable_evaluations": expected_comparable,
            "status_counts": status_counts,
            "zero_comparable_notice": (
                "0 comparable · N/A — do not fabricate semantic declarations or treat literal equality as classification accuracy."
                if expected_comparable == 0 else None
            ),
            "guardrails": [
                "Preflight generates advisory diagnostics only and never auto-confirms mappings.",
                "Conditionally comparable reflects user-declared terms only, not verified entity identity.",
                "Literal text equality does not establish taxonomy or classification equivalence.",
            ],
        },
    }


def markdown_preflight_lines(result):
    """Deterministic concise preflight summary for Markdown reports from snapshot result (no raw bundles needed)."""
    meta = result["metadata"]
    config = meta["configuration"]
    mappings = config["mapping"]["mappings"]
    sp = result["summary"].get("spatial_summary")
    aoi = meta.get("aoi")
    one_to_one = sp["components"]["one_to_one"] if sp else result["summary"]["relationships"].get("one_to_one", 0)
    lines = [
        "",
        "### 2b. Attribute comparability preflight",
        "",
        f'- **Preflight scope binding**: config `{meta["configuration_sha256"][:16]}` · '
        f'study area `{aoi["source_name"] if aoi else "All sources"}` · '
        f'1:1 candidate pairs denominator: `{one_to_one}`.',
    ]
    if not mappings:
        lines.append(
            "- **Readiness**: 0 field mappings configured · **0 comparable · N/A** "
            "(geometry-only mode; do not fabricate definitions to force attribute comparison)."
        )
        return lines

    by_map = result["summary"]["by_mapping"]
    one_to_one_ids = {c["id"] for c in result["cases"] if c["relation"] == "one_to_one"}
    cond_total = 0
    for row in mappings:
        mid = row["id"]
        stats = by_map.get(mid, {})
        comp = stats.get("comparable", 0)
        cond_total += comp
        map_1to1_facts = [f for f in result["facts"] if f["mapping_id"] == mid and f["case_id"] in one_to_one_ids]
        missing_1to1 = sum(1 for f in map_1to1_facts if "missing" in f["reasons"])
        invalid_1to1 = sum(1 for f in map_1to1_facts if "invalid" in f["reasons"])
        overlap_1to1 = sum(1 for f in map_1to1_facts if "missing" in f["reasons"] and "invalid" in f["reasons"])
        unit_unknown = False
        unit_incompatible = False
        u_reasons = []
        if row["method"] == "numeric":
            _, unit_unknown, unit_incompatible, u_reasons, _ = _diagnose_numeric_units(row)
        decl = row.get("declaration")
        semantic_incompatible = row["semantic"] == "incompatible" or (decl and decl.get("compatible") is False)
        unverified_decl = any("compatibility_unverified" in f["reasons"] for f in map_1to1_facts) or (
            not semantic_incompatible and (
                not decl or decl.get("compatible") is not True or row["semantic"] != "user_declared"
                or any(
                    decl.get(t) is None or str(decl.get(t)).strip().lower() in {"", "unknown", "unverified", "?"}
                    for t in ("definition", "statistical_object", "aggregation", "temporal_basis", "conditions", "uncertainty")
                )
            )
        )
        type_mismatch = row["method"] == "numeric" and one_to_one > 0 and comp == 0 and invalid_1to1 > 0
        all_missing = one_to_one > 0 and comp == 0 and missing_1to1 == one_to_one

        diag_reasons = list(u_reasons)
        if type_mismatch:
            diag_reasons.append("type_mismatch")
        if all_missing:
            diag_reasons.append("all_missing_in_1to1")
        if semantic_incompatible:
            diag_reasons.append("semantic_incompatible")
        elif unverified_decl:
            diag_reasons.append("compatibility_unverified")
            if row["declared_type"] in ("categorical", "text"):
                diag_reasons.append("taxonomy_unverified")

        if row["confirmation"] == "excluded" or semantic_incompatible or unit_incompatible or type_mismatch:
            st = "Incompatible"
        elif all_missing:
            st = "Missing field"
        elif row["confirmation"] != "confirmed":
            st = "Pending pairing"
        elif row["method"] not in ("numeric", "exact") or one_to_one == 0:
            st = "Observe only"
        elif unit_unknown or unverified_decl:
            st = "Needs definition"
        elif comp > 0:
            st = "Conditionally comparable (entity identity unverified)"
        else:
            st = "Observe only"

        overlap_note = (
            f" ({overlap_1to1} overlapping missing+invalid)" if overlap_1to1 else ""
        )
        reason_str = ", ".join(diag_reasons) or "none"
        lines.append(
            f'- `{row["primary"]["field"]}` ↔ `{row["comparison"]["field"]}` ({row["declared_type"]}/{row["method"]}): '
            f'**{st}** · comparable `{comp}` / 1:1 `{one_to_one}` '
            f'(missing `{missing_1to1}`, invalid `{invalid_1to1}`{overlap_note}) · reasons: {reason_str}.'
        )
    if cond_total == 0:
        lines.append(
            "- **Notice**: **0 comparable · N/A** — literal equality does not establish taxonomy accuracy; "
            "do not fabricate semantic declarations."
        )
    return lines
