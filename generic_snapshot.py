"""Local-only archival records. No file paths or network capabilities."""
from decimal import Decimal, localcontext
from fractions import Fraction
import json

import engine
from transport import decode
from generic_aoi import apply_aoi, project_aoi, validate_aoi_config
from generic_comparison import compare, spatial_settings
from generic_foundation import canonical, digest, revision, COMPARISON_VALIDATOR, ROLES
from generic_metrics import PARSER, REGISTRY
from generic_preflight import markdown_preflight_lines

MODE = "generic_spatial"
VERSION = "comparison/3"
SNAP = "generic-evidence/1"
PROJECT = "generic-project/1"
STATES = ("Review completed", "Needs investigation", "Excluded from further review", "Decision recorded")


def require(ok, message="Corrupt or incompatible generic evidence"):
    if not ok:
        raise ValueError(message)


def display(value, signed=False):
    """Minimum two decimal places, six fractional places max. Exact strings stay separate."""
    if value is None:
        return "undefined"
    q = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = max(32, len(str(q.numerator)) + 10)
        number = Decimal(q.numerator) / Decimal(q.denominator)
        text = format(number, ".6f").rstrip("0")
        if q and abs(number) < Decimal("0.000001"):
            text = format(number, ".4E")
        else:
            text += "0" * max(0, 2 - len(text.split(".")[1]))
        return ("+" if signed and q > 0 else "") + text


def presentation(fact):
    m = fact.get("metrics")
    if not m:
        return {}
    return {k: display(m[k], k in ("signed", "relative_percent"))
            for k in ("primary", "comparison", "absolute", "signed", "relative_percent", "absolute_limit") if k in m}


def geometry(bundles, config, cases=None):
    scopes = spatial_settings(bundles, config)[0]
    crs, window = engine.projectors(bundles, berlin=False)
    groups = engine.select_geometries(bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False)[0]
    aoi_window = []
    aoi_shapes = []
    if config.get("aoi") is not None:
        aoi_geom = project_aoi(config["aoi"], crs)
        groups, _, _ = apply_aoi(groups, aoi_geom)
        aoi_window = engine.drawing(aoi_geom)
        aoi_shapes = [aoi_geom]
    features = {}
    for slot, group in groups.items():
        links = {} if cases is None else {uid: c["id"] for c in cases for uid in c["members"][slot]}
        if cases is not None:
            require(set(links) == set(group) and len(group) == sum(len(c["members"][slot]) for c in cases))
        features[slot] = {uid: dict(shape=engine.drawing(g), case=links.get(uid)) for uid, g in group.items()}
    all_shapes = [g for group in groups.values() for g in group.values()] + aoi_shapes
    return dict(mode=MODE, features=features, window=aoi_window, context=[],
                bounds=engine.union_bounds(all_shapes))


def seal(body):
    return dict(body, sha256=digest(body))


def snapshot(bundles, config, objective):
    require(isinstance(objective, str) and objective.strip(), "Enter a research objective")
    result = compare(bundles, config)
    return seal(dict(mode=MODE, version=SNAP, implementation=VERSION, objective=objective, result=result))


def validate(s):
    require(s["mode"] == MODE and s["version"] == SNAP and s["implementation"] == VERSION,
            "Incompatible evidence version")
    require(s["sha256"] == digest({k: v for k, v in s.items() if k != "sha256"}))
    r = s["result"]
    meta = r["metadata"]
    config = meta["configuration"]
    require(r["mode"] == meta["mode"] == MODE and r["binding"] == digest(meta)
            and meta["configuration_sha256"] == digest(config)
            and COMPARISON_VALIDATOR.is_valid(config["mapping"]))
    if config.get("aoi") is not None:
        validate_aoi_config(config["aoi"])
        require(meta.get("aoi", {}).get("sha256") == config["aoi"]["sha256"])
    rows = {m["id"]: m for m in config["mapping"]["mappings"]}
    cases = {c["id"]: c for c in r["cases"]}
    require(len(cases) == len(r["cases"]) and len(rows) == len(config["mapping"]["mappings"]))
    require(all(revision(m) == m["revision"] for m in rows.values()))
    seen = set()
    for f in r["facts"]:
        pair = f["case_id"], f["mapping_id"]
        require(pair not in seen and f["revision"] == rows[pair[1]]["revision"] and f["binding"] == r["binding"])
        seen.add(pair)
        require(f["evidence_id"] == digest([cases[pair[0]], {k: v for k, v in f.items() if k != "evidence_id"}]))
    require(len(seen) == len(rows) * len(cases))
    return cases


def _validate_history(history, active_sha):
    require(isinstance(history, list))
    seen_snaps = set()
    for entry in history:
        require(isinstance(entry, dict) and set(entry) == {"snapshot", "objective", "reviews"})
        snap_sha = entry["snapshot"]
        require(isinstance(snap_sha, str) and len(snap_sha) == 64 and all(c in "0123456789abcdef" for c in snap_sha))
        require(snap_sha != active_sha, "Historical review snapshot must differ from active snapshot")
        require(snap_sha not in seen_snaps, "Duplicate historical review snapshot")
        seen_snaps.add(snap_sha)
        require(isinstance(entry["objective"], str))
        revs = entry["reviews"]
        require(isinstance(revs, dict))
        for key, row in revs.items():
            require(isinstance(row, dict) and row.get("case") == key and row.get("snapshot") == snap_sha
                    and row.get("state") in STATES and isinstance(row.get("note"), str))


def project(s, reviews, selected, history=None):
    cases = validate(s)
    require(selected in cases or (not cases and selected is None))
    require(isinstance(reviews, dict))
    for key, row in reviews.items():
        require(key in cases and row["case"] == key and row["snapshot"] == s["sha256"]
                and row["state"] in STATES and isinstance(row["note"], str))
    body = dict(mode=MODE, version=PROJECT, snapshot=s, reviews=reviews, selected=selected)
    if history:
        _validate_history(history, s["sha256"])
        body["history"] = history
    return seal(body)


def reopen(text, bundles=None):
    p = decode(text)
    require(canonical(p) == canonical(project(p["snapshot"], p["reviews"], p["selected"], p.get("history"))))
    s = p["snapshot"]
    meta = s["result"]["metadata"]
    if meta["parser"] != PARSER or meta["registry"] != REGISTRY:
        return p, "incompatible"
    if not bundles or set(bundles) != set(ROLES.values()):
        return p, "sources unavailable"
    if meta["sources"] != {k: engine.layer_identity(v) for k, v in bundles.items()}:
        return p, "source mismatch"
    fresh = snapshot(bundles, meta["configuration"], s["objective"])
    return p, "current" if fresh["sha256"] == s["sha256"] else "stale computation"


def _pct(value):
    return "N/A (0 denominator)" if value is None else f"{value * 100:.2f}%"


def markdown(p):
    """Indent untrusted text as literal blocks, including every newline."""
    s = p["snapshot"]
    require(p == project(s, p["reviews"], p["selected"], p.get("history")))
    result = s["result"]
    meta = result["metadata"]
    counts = result["summary"]
    sp = counts.get("spatial_summary")
    attr = counts.get("attribute_comparison")
    lines = ["# Spatial research · local full evidence", "",
             "Geometric overlap does not establish that two records represent the same real-world entity. "
             "No-candidate records are not proof of missing data. Declarations are conditional. "
             "Literal agreement does not verify taxonomy. Review is a workflow state. "
             "Hashes check integrity only. Inspect before sharing."]

    def block(title, value):
        lines.extend(["", "## " + title, ""])
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        lines.extend("    " + line for line in text.splitlines())

    block("Research objective", s["objective"])

    lines.extend(["", "## Quality summary", ""])
    if sp:
        pr = sp["pairs"]
        cp = sp["components"]
        cs = sp["cases"]
        aoi_info = sp.get("aoi")
        lines.extend([
            "### 1. Spatial correspondence (geometry-first)",
            "",
        ])
        if aoi_info:
            lines.extend([
                f'- **Common study area (AOI)**: `{aoi_info["source_name"]}` ({aoi_info["mode"]}) · '
                f'CRS `{aoi_info["crs"]}` ({aoi_info["crs_units"]}) · admission rule `{aoi_info["admission_rule"]}` · '
                f'area {aoi_info["area_m2"]} m² · SHA-256 `{aoi_info["sha256"][:16]}`.',
                f'- **AOI boundary-crossing cases**: {cp.get("crosses_aoi_boundary", 0)} (full original polygons retained without clipping).',
            ])
        else:
            lines.append("- **Study area**: All sources (no explicit AOI applied).")
        lines.extend([
            f'- **Intersecting pairs**: {pr["raw_intersecting"]} raw intersecting '
            f'({pr["positive_area"]} positive-area, {pr["boundary_only"]} boundary-only); '
            f'**{pr["threshold_candidates"]} threshold candidate pairs** '
            f'({pr["below_threshold_positive_area"]} positive-area pairs below threshold).',
            f'- **Candidate components (with ≥1 threshold candidate)**: **{cp["total_with_candidates"]}** '
            f'({cp["one_to_one"]} one-to-one, {cp["one_to_many"]} one-to-many, '
            f'{cp["many_to_one"]} many-to-one, {cp["ambiguous_many_to_many"]} many-to-many).',
            f'- **Geometry review flags**: {cp["weak_overlap_one_to_one"]} weak-overlap one-to-one (IoU < 0.50); '
            f'{cp["competing_below_threshold"]} cases with competing below-threshold overlaps.',
            f'- **Total review cases**: **{cs["total"]}** = {cs["candidate_components"]} candidate components '
            f'+ {cs["no_candidate_records"]} no-candidate records (not proof of missing data).',
            "",
            "| Layer | Imported | Valid geometry | In scope | Excluded (reasons) | Intersects any | Positive-area | In candidate components | In 1:1 | In complex | No candidate |",
            "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
        ])
        for role, label in (("primary", "Primary"), ("comparison", "Comparison")):
            ly = sp["layers"][role]
            excl = ", ".join(f"{k}: {v}" for k, v in sorted(ly["exclusions"].items())) or "none"
            lines.append(
                f'| {label} | {ly["imported"]} | {ly["valid_geometry"]} | {ly["in_scope"]} | '
                f'{ly["excluded_total"]} ({excl}) | {ly["intersects_any"]} | {ly["positive_area_any"]} | '
                f'{ly["in_candidate_components"]} ({_pct(ly["threshold_correspondence_rate"])}) | '
                f'{ly["in_one_to_one"]} ({_pct(ly["one_to_one_rate"])}) | '
                f'{ly["in_complex_components"]} | {ly["no_candidate"]} |'
            )
        lines.extend(["", "_Percentages show threshold spatial correspondence share of in-scope geometries, "
                      "not entity match accuracy. Features outside the AOI, no-candidate records, and coverage "
                      "differences are not proof of missing data._"])
    else:
        lines.append(f'- Total cases: {counts["case_count"]}.')

    lines.extend(["", "### 2. Attribute comparison status", ""])
    ov = counts["overall"]
    if attr and attr["mapping_count"] == 0:
        lines.append(
            "- **Geometry-only mode**: 0 field mappings configured; 0 attribute evaluations performed. "
            "Disagreement rate: N/A (no attribute evaluations; not 0%)."
        )
    else:
        mapping_n = attr["mapping_count"] if attr else len(meta["configuration"]["mapping"]["mappings"])
        rate_text = ("N/A (0 comparable evaluations; not 0%)"
                     if ov["disagreement_rate"] is None else f'{ov["disagreement_rate"] * 100:.2f}%')
        lines.extend([
            f'- **Mappings configured**: {mapping_n}.',
            f'- **Evaluations**: {ov["evaluations"]} total · {ov["comparable"]} comparable · '
            f'{ov["non_comparable"]} non-comparable · {ov["missing"]} missing · '
            f'{ov["invalid"]} invalid · {ov["excluded"]} excluded.',
            f'- **Disagreements among comparable evaluations**: {ov["disagreements"]} · '
            f'Disagreement rate: {rate_text}.',
        ])

    lines.extend(markdown_preflight_lines(result))

    review_counts = {}
    for item in p["reviews"].values():
        review_counts[item["state"]] = review_counts.get(item["state"], 0) + 1
    review_text = (", ".join(f"{k}: {v}" for k, v in sorted(review_counts.items()))
                   if review_counts else "0 cases reviewed")
    lines.extend(["", "### 3. Workflow review status", "", f"- {len(p['reviews'])} of {counts['case_count']} cases reviewed ({review_text})."])

    lines.extend(["", "## Findings", ""])
    if sp:
        lines.append(
            f'{sp["pairs"]["threshold_candidates"]} threshold candidate pairs grouped into '
            f'{sp["components"]["total_with_candidates"]} candidate components plus '
            f'{sp["cases"]["no_candidate_records"]} no-candidate records ({sp["cases"]["total"]} total review cases). '
            f'{ov["comparable"]} of {ov["evaluations"]} attribute mapping evaluations are comparable.'
        )
    else:
        lines.append(
            f'{counts["case_count"]} total review cases. {ov["comparable"]} of '
            f'{ov["evaluations"]} mapping evaluations are comparable.'
        )
    lines.extend(["", "Differences use comparison minus primary. Absolute limits are inclusive. "
                  "Rounded values below are for display. See the evidence appendix for exact values.", ""])
    if not result["facts"]:
        lines.append("    No attribute evaluations in this snapshot (geometry-only mode).")
    for f in result["facts"]:
        m = f.get("metrics")
        text = ", ".join(f["reasons"]) or f["state"]
        if m:
            view = presentation(f)
            text = f'{view["signed"]} {m["unit"]} · {m["direction"]} · absolute {view["absolute"]} {m["unit"]}'
            text += " · relative " + (view["relative_percent"] + "%" if m["relative_percent"] is not None
                                       else "undefined (" + m["relative_reason"] + ")")
            if "within_absolute" in m:
                text += " · " + ("within" if m["within_absolute"] else "outside") + " ±" + view["absolute_limit"]
        if "literal_equal" in f:
            text = ("Literal match" if f["literal_equal"] else "Literal disagreement") + " · " + text
        label = f'{f["case_id"]} / {f["mapping_id"]} · {text} · [{f["evidence_id"][:12]}]'
        lines.extend("    " + line for line in label.splitlines())
    block("Snapshot", {k: s[k] for k in ("sha256", "version", "implementation")})
    block("Sources and methods", {k: v for k, v in meta.items() if k not in ("unit_table", "configuration")})
    block("Scope, thresholds and mappings", meta["configuration"])
    block("Populations and denominators · eligible = current scope", result["summary"])
    for f in result["facts"]:
        block("Evidence · exact observations and citation", f)
    block("Candidate membership", result["cases"])
    for item in p["reviews"].values():
        block("Review", {k: item[k] for k in ("case", "state", "snapshot")})
        block("Notes", item["note"])
    for entry in p.get("history") or []:
        block("Historical review archive (prior snapshot · read-only)", entry)
    return "\n".join(lines) + "\n"


def summary_markdown(p):
    """Concise, human-readable audit summary bound to the exact same snapshot (no raw full-case JSON dump)."""
    s = p["snapshot"]
    require(p == project(s, p["reviews"], p["selected"], p.get("history")))
    result = s["result"]
    meta = result["metadata"]
    config = meta["configuration"]
    counts = result["summary"]
    sp = counts.get("spatial_summary")
    attr = counts.get("attribute_comparison")
    ov = counts["overall"]
    rule = config["rule"]
    aoi_info = sp.get("aoi") if sp else meta.get("aoi")

    lines = [
        "# Spatial research · concise review summary",
        "",
        "Geometric overlap does not establish that two records represent the same real-world entity. "
        "Features outside the AOI, no-candidate records, and coverage differences are not proof of missing data. "
        "Declarations are conditional. Literal agreement does not verify taxonomy. Review is a workflow state.",
        "",
        "## 1. Snapshot & provenance",
        "",
        f'- **Snapshot SHA-256**: `{s["sha256"]}` (`{s["version"]}` / `{s["implementation"]}`)',
        f'- **Configuration SHA-256**: `{meta["configuration_sha256"]}`',
        f'- **Analysis CRS**: `{meta["analysis_crs"]}`',
        "- **Research objective**:",
        "",
    ]
    lines.extend("    " + line for line in s["objective"].splitlines())
    lines.extend([
        "",
        "| Role | Layer | Format | Source CRS | Imported | File SHA-256 (prefix) |",
        "|---|---|---|---|---:|---|",
    ])
    for role, slot in ROLES.items():
        src = meta["sources"][slot]
        lines.append(
            f'| {role.title()} | `{src["layer"]}` | {src["format"]} | `{src["source_crs"]}` | '
            f'{src["count"]} | `{src["fingerprint"][:16]}` |'
        )

    lines.extend(["", "## 2. Study area (AOI) & spatial thresholds", ""])
    if aoi_info:
        lines.append(
            f'- **Common study area (AOI)**: `{aoi_info["source_name"]}` ({aoi_info["mode"]}) · '
            f'CRS `{aoi_info["crs"]}` ({aoi_info["crs_units"]}) · admission `{aoi_info["admission_rule"]}` · '
            f'area `{aoi_info["area_m2"]} m²` · SHA-256 `{aoi_info["sha256"][:16]}`.'
        )
    else:
        lines.append("- **Study area**: All sources (no explicit AOI applied).")
    lines.append(
        f'- **Spatial thresholds** (`{meta["algorithm"]}`): `min_area_m2 >= {rule["min_area_m2"]}`, '
        f'`iou >= {rule["iou"]}` OR (`larger_fraction >= {rule["larger_fraction"]}` and '
        f'`smaller_fraction >= {rule["smaller_fraction"]}`).'
    )

    lines.extend(["", "## 3. Spatial correspondence & three denominators", ""])
    if sp:
        pr, cp, cs = sp["pairs"], sp["components"], sp["cases"]
        lines.extend([
            f'- **Intersecting pairs**: `{pr["raw_intersecting"]}` raw (`{pr["positive_area"]}` positive-area, '
            f'`{pr["boundary_only"]}` boundary-only) → **`{pr["threshold_candidates"]}` threshold candidate pairs** '
            f'(`{pr["below_threshold_positive_area"]}` positive-area below threshold).',
            f'- **Candidate components**: **`{cp["total_with_candidates"]}`** '
            f'(`{cp["one_to_one"]}` 1:1, `{cp["one_to_many"]}` 1:N, `{cp["many_to_one"]}` N:1, '
            f'`{cp["ambiguous_many_to_many"]}` N:N).',
            f'- **Flags**: `{cp["weak_overlap_one_to_one"]}` weak 1:1 (IoU < 0.50); '
            f'`{cp["competing_below_threshold"]}` competing below-threshold; '
            f'`{cp.get("crosses_aoi_boundary", 0)}` crossing AOI boundary (unclipped full geometry).',
            f'- **Total review cases**: **`{cs["total"]}`** = `{cs["candidate_components"]}` candidate components '
            f'+ `{cs["no_candidate_records"]}` no-candidate records.',
            "",
            "| Layer | Full layer | Valid | In scope (AOI) | Excluded (reasons) | 1:1 candidates | Threshold correspondence | In complex | No candidate |",
            "|---|---:|---:|---:|---|---:|---:|---:|---:|",
        ])
        for role, label in (("primary", "Primary"), ("comparison", "Comparison")):
            ly = sp["layers"][role]
            excl = ", ".join(f"{k}: {v}" for k, v in sorted(ly["exclusions"].items())) or "none"
            lines.append(
                f'| {label} | {ly["imported"]} | {ly["valid_geometry"]} | {ly["in_scope"]} | '
                f'{ly["excluded_total"]} ({excl}) | {ly["in_one_to_one"]} ({_pct(ly["one_to_one_rate"])}) | '
                f'{ly["in_candidate_components"]} ({_pct(ly["threshold_correspondence_rate"])}) | '
                f'{ly["in_complex_components"]} | {ly["no_candidate"]} |'
            )
        lines.extend(["", "_Percentages show threshold spatial correspondence share of in-scope geometries, "
                      "not entity match accuracy._"])
    else:
        lines.append(f'- Total review cases: `{counts["case_count"]}`.')

    lines.extend(["", "## 4. Attribute comparability & limitations", ""])
    if attr and attr["mapping_count"] == 0:
        lines.append(
            "- **Geometry-only mode**: 0 field mappings configured · **0 comparable · N/A** "
            "(not 0% error rate)."
        )
    else:
        rate_text = "N/A (0 comparable)" if ov["disagreement_rate"] is None else f'{ov["disagreement_rate"] * 100:.2f}%'
        lines.append(
            f'- **Evaluations**: `{ov["evaluations"]}` total · `{ov["comparable"]}` comparable · '
            f'`{ov["disagreements"]}` disagreements (rate: {rate_text}).'
        )
    lines.extend(markdown_preflight_lines(result))

    lines.extend(["", "## 5. Reviewed cases & key evidence citations", ""])
    reviews = p["reviews"]
    if not reviews:
        lines.append(f'- 0 of `{counts["case_count"]}` cases reviewed in this snapshot.')
    else:
        lines.append(f'- **{len(reviews)}** of `{counts["case_count"]}` cases reviewed:')
        cases_by_id = {c["id"]: c for c in result["cases"]}
        facts_by_case = {}
        for f in result["facts"]:
            facts_by_case.setdefault(f["case_id"], []).append(f["evidence_id"][:12])
        for cid in sorted(reviews):
            item = reviews[cid]
            case = cases_by_id[cid]
            warns = ", ".join(case.get("warnings", [])) or "none"
            ev_ids = ", ".join(facts_by_case.get(cid, [])) or "geometry-only"
            lines.extend([
                "",
                f'### `{cid}` · {case["relation"]} · **{item["state"]}**',
                f'- Warnings: `{warns}` · Members: primary `{len(case["members"]["alkis"])}`, '
                f'comparison `{len(case["members"]["osm"])}` · Evidence IDs: `{ev_ids}`',
                "- Notes:",
                "",
            ])
            lines.extend("    " + line for line in (item["note"] or "(no notes)").splitlines())

    history = p.get("history") or []
    if history:
        lines.extend(["", "## 6. Historical review archive (prior snapshots · read-only)", ""])
        for entry in history:
            lines.append(
                f'- Snapshot `{entry["snapshot"][:16]}`: `{len(entry["reviews"])}` archived review(s) '
                f'(not transferred to active snapshot).'
            )
    return "\n".join(lines) + "\n"
