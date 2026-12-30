"""G5.1 GIS-ready GeoPackage and CSV review layer exporters (offline, stdlib sqlite3 + shapely + pyproj)."""
import csv
from datetime import datetime, timezone
import io
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory

from pyproj import CRS
from shapely import to_wkb
from shapely.geometry import MultiPolygon, shape

import engine
from generic_aoi import apply_aoi, project_aoi
from generic_comparison import spatial_settings
from generic_foundation import ROLES

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

REVIEW_COLUMNS = (
    "source_role",
    "source_layer",
    "source_crs",
    "native_source_id",
    "feature_uid",
    "case_id",
    "relation",
    "warnings",
    "crosses_aoi_boundary",
    "case_crosses_aoi_boundary",
    "review_state",
    "review_note",
    "snapshot_sha256",
    "aoi_sha256",
    "export_scope",
)

PAIR_COLUMNS = (
    "primary_case_id",
    "comparison_case_id",
    "same_case",
    "primary_relation",
    "comparison_relation",
    "primary_feature_uid",
    "primary_native_source_id",
    "comparison_feature_uid",
    "comparison_native_source_id",
    "pair_relation",
    "intersection_m2",
    "primary_area_m2",
    "comparison_area_m2",
    "primary_overlap_ratio",
    "comparison_overlap_ratio",
    "iou",
    "threshold_accepted",
    "primary_review_state",
    "comparison_review_state",
    "snapshot_sha256",
    "aoi_sha256",
    "export_scope",
)

SUMMARY_COLUMNS = (
    "export_scope",
    "cases",
    "primary_features",
    "comparison_features",
    "intersecting_pairs",
    "threshold_candidate_pairs",
    "below_threshold_pairs",
    "excluded_cross_scope_pairs",
    "excluded_cross_scope_threshold_pairs",
    "excluded_cross_scope_below_threshold_pairs",
    "snapshot_sha256",
    "aoi_sha256",
)


def sanitize_csv_cell(value, *, numeric=False):
    if value is None:
        return ""
    if numeric and isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    text = str(value)
    stripped = text.lstrip(" ")
    if text and (text[0] in FORMULA_PREFIXES or (stripped and stripped[0] in FORMULA_PREFIXES)):
        return "'" + text
    return text


def native_id_text(feature):
    raw = feature.get("source_id")
    if isinstance(raw, dict) and "integer_decimal" in raw:
        return str(raw["integer_decimal"])
    if raw is None:
        return ""
    return str(raw)


def _select_cases(result, scope, case_ids):
    if scope not in ("all", "filtered"):
        raise ValueError("Export scope must be 'all' or 'filtered'.")
    all_cases = result["cases"]
    if scope == "all":
        return all_cases
    if not isinstance(case_ids, list):
        raise ValueError("Filtered export requires an explicit list of case IDs.")
    wanted = set(case_ids)
    valid = {c["id"] for c in all_cases}
    if not wanted.issubset(valid):
        raise ValueError("Export filter references unknown case IDs.")
    return [c for c in all_cases if c["id"] in wanted]


def _feature_boundary_crossing(bundles, config, analysis_crs):
    """Compute per-feature AOI boundary-crossing UIDs using the exact same projection/admission pipeline."""
    aoi_cfg = config.get("aoi")
    if not aoi_cfg:
        return {"alkis": set(), "osm": set()}
    scopes = spatial_settings(bundles, config)[0]
    geoms = engine.select_geometries(
        bundles, {"scopes": scopes}, analysis_crs, None, exclude_building_parts=False
    )[0]
    aoi_geom = project_aoi(aoi_cfg, analysis_crs)
    _, _, crossing = apply_aoi(geoms, aoi_geom)
    return crossing


def _collect_rows(bundles, p, scope, case_ids):
    s = p["snapshot"]
    result = s["result"]
    meta = result["metadata"]
    config = meta["configuration"]
    snap_sha = s["sha256"]
    aoi_cfg = config.get("aoi")
    aoi_sha = aoi_cfg["sha256"] if aoi_cfg else ""
    reviews = p["reviews"]
    selected_cases = _select_cases(result, scope, case_ids)

    crossing_by_slot = _feature_boundary_crossing(bundles, config, meta["analysis_crs"])

    features_by_slot = {
        slot: {f["key"]: f for f in bundles[slot][0]["features"]}
        for slot in ROLES.values()
    }
    native_geom_by_slot = {slot: bundles[slot][1] for slot in ROLES.values()}

    all_uid_to_case = {"alkis": {}, "osm": {}}
    for case in result["cases"]:
        for slot in ("alkis", "osm"):
            for uid in case["members"][slot]:
                all_uid_to_case[slot][uid] = case

    role_rows = {"primary": [], "comparison": []}
    role_geoms = {"primary": [], "comparison": []}
    exported_uids = {"alkis": set(), "osm": set()}

    for case in selected_cases:
        cid = case["id"]
        rel = case["relation"]
        warns = case.get("warnings", [])
        warn_str = ";".join(warns)
        case_crosses = 1 if "crosses_aoi_boundary" in warns else 0
        rev = reviews.get(cid, {})
        rev_state = rev.get("state", "")
        rev_note = rev.get("note", "")

        for role, slot in ROLES.items():
            ds = bundles[slot][0]
            layer_name = ds["layer"]
            src_crs = ds["provenance"]["source_crs"]
            for uid in case["members"][slot]:
                exported_uids[slot].add(uid)
                feat = features_by_slot[slot][uid]
                geom = native_geom_by_slot[slot].get(uid)
                if geom is None or geom.is_empty or not geom.is_valid:
                    raise ValueError(f"Exported feature {uid} lacks a valid original geometry.")
                feat_crosses = 1 if uid in crossing_by_slot[slot] else 0
                row = {
                    "source_role": role,
                    "source_layer": layer_name,
                    "source_crs": src_crs,
                    "native_source_id": native_id_text(feat),
                    "feature_uid": uid,
                    "case_id": cid,
                    "relation": rel,
                    "warnings": warn_str,
                    "crosses_aoi_boundary": feat_crosses,
                    "case_crosses_aoi_boundary": case_crosses,
                    "review_state": rev_state,
                    "review_note": rev_note,
                    "snapshot_sha256": snap_sha,
                    "aoi_sha256": aoi_sha,
                    "export_scope": scope,
                }
                role_rows[role].append(row)
                role_geoms[role].append(geom)

    pair_rows = []
    excluded_cross_scope = 0
    excluded_cross_scope_threshold = 0
    excluded_cross_scope_below = 0

    for edge in result["intersections"]:
        a_uid, o_uid = edge["alkis"], edge["osm"]
        a_in = a_uid in exported_uids["alkis"]
        o_in = o_uid in exported_uids["osm"]
        if not a_in and not o_in:
            continue
        accepted = 1 if edge.get("accepted") else 0
        if not (a_in and o_in):
            excluded_cross_scope += 1
            if accepted:
                excluded_cross_scope_threshold += 1
            else:
                excluded_cross_scope_below += 1
            continue
        p_case = all_uid_to_case["alkis"][a_uid]
        c_case = all_uid_to_case["osm"][o_uid]
        p_cid, c_cid = p_case["id"], c_case["id"]
        pair_rows.append({
            "primary_case_id": p_cid,
            "comparison_case_id": c_cid,
            "same_case": 1 if p_cid == c_cid else 0,
            "primary_relation": p_case["relation"],
            "comparison_relation": c_case["relation"],
            "primary_feature_uid": a_uid,
            "primary_native_source_id": native_id_text(features_by_slot["alkis"][a_uid]),
            "comparison_feature_uid": o_uid,
            "comparison_native_source_id": native_id_text(features_by_slot["osm"][o_uid]),
            "pair_relation": edge["relation"],
            "intersection_m2": edge["intersection_m2"],
            "primary_area_m2": edge["alkis_m2"],
            "comparison_area_m2": edge["osm_m2"],
            "primary_overlap_ratio": edge["alkis_overlap_ratio"],
            "comparison_overlap_ratio": edge["osm_overlap_ratio"],
            "iou": edge["iou"],
            "threshold_accepted": accepted,
            "primary_review_state": reviews.get(p_cid, {}).get("state", ""),
            "comparison_review_state": reviews.get(c_cid, {}).get("state", ""),
            "snapshot_sha256": snap_sha,
            "aoi_sha256": aoi_sha,
            "export_scope": scope,
        })

    threshold_pairs = sum(r["threshold_accepted"] for r in pair_rows)
    counts = {
        "export_scope": scope,
        "cases": len(selected_cases),
        "primary_features": len(role_rows["primary"]),
        "comparison_features": len(role_rows["comparison"]),
        "intersecting_pairs": len(pair_rows),
        "threshold_candidate_pairs": threshold_pairs,
        "below_threshold_pairs": len(pair_rows) - threshold_pairs,
        "excluded_cross_scope_pairs": excluded_cross_scope,
        "excluded_cross_scope_threshold_pairs": excluded_cross_scope_threshold,
        "excluded_cross_scope_below_threshold_pairs": excluded_cross_scope_below,
        "has_aoi": bool(aoi_cfg),
    }
    return role_rows, role_geoms, pair_rows, aoi_cfg, counts


def export_review_csv(bundles, p, *, scope="all", case_ids=None):
    role_rows, _, pair_rows, _, counts = _collect_rows(bundles, p, scope, case_ids)

    numeric_review_cols = {"crosses_aoi_boundary", "case_crosses_aoi_boundary"}
    feat_buf = io.StringIO()
    writer = csv.writer(feat_buf, lineterminator="\n")
    writer.writerow(REVIEW_COLUMNS)
    for role in ("primary", "comparison"):
        for row in role_rows[role]:
            writer.writerow([
                sanitize_csv_cell(row[col], numeric=(col in numeric_review_cols))
                for col in REVIEW_COLUMNS
            ])

    numeric_pair_cols = {
        "same_case", "intersection_m2", "primary_area_m2", "comparison_area_m2",
        "primary_overlap_ratio", "comparison_overlap_ratio", "iou", "threshold_accepted",
    }
    pair_buf = io.StringIO()
    pwriter = csv.writer(pair_buf, lineterminator="\n")
    pwriter.writerow(PAIR_COLUMNS)
    for row in pair_rows:
        pwriter.writerow([
            sanitize_csv_cell(row[col], numeric=(col in numeric_pair_cols))
            for col in PAIR_COLUMNS
        ])

    return {
        "features_csv": feat_buf.getvalue(),
        "pairs_csv": pair_buf.getvalue(),
        "counts": counts,
    }


def _resolve_gpkg_srs(crs_str):
    crs = CRS.from_user_input(crs_str)
    epsg = crs.to_epsg()
    if epsg is not None:
        srs_id = int(epsg)
        org = "EPSG"
        org_id = int(epsg)
    elif crs.is_geographic and crs.datum and "WGS" in crs.datum.name.upper():
        srs_id = 4326
        org = "EPSG"
        org_id = 4326
    else:
        srs_id = 100000
        org = "NONE"
        org_id = 100000
    wkt = crs.to_wkt("WKT1_GDAL")
    return srs_id, crs.name or crs_str, org, org_id, wkt


def _gpkg_blob(geom, srs_id):
    # OGC GeoPackage Standard Binary: 'GP' (2B), version=0 (1B), flags (1B: little-endian=1, XY envelope=2 -> 3),
    # srs_id (4B int32 LE), envelope (minx, maxx, miny, maxy as 4x float64 LE), ISO WKB.
    minx, miny, maxx, maxy = geom.bounds
    header = struct.pack("<2sBBi4d", b"GP", 0, 0x03, srs_id, minx, maxx, miny, maxy)
    return header + to_wkb(geom, byte_order=1, output_dimension=2)


def _init_gpkg_schema(db):
    db.execute("PRAGMA application_id = 0x47504B47")
    db.execute("PRAGMA user_version = 10300")
    db.executescript("""
        CREATE TABLE gpkg_spatial_ref_sys (
            srs_name TEXT NOT NULL,
            srs_id INTEGER NOT NULL PRIMARY KEY,
            organization TEXT NOT NULL,
            organization_coordsys_id INTEGER NOT NULL,
            definition TEXT NOT NULL,
            description TEXT
        );
        CREATE TABLE gpkg_contents (
            table_name TEXT NOT NULL PRIMARY KEY,
            data_type TEXT NOT NULL,
            identifier TEXT UNIQUE,
            description TEXT DEFAULT '',
            last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE,
            srs_id INTEGER,
            CONSTRAINT fk_gc_r_srs_id FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id)
        );
        CREATE TABLE gpkg_geometry_columns (
            table_name TEXT NOT NULL,
            column_name TEXT NOT NULL,
            geometry_type_name TEXT NOT NULL,
            srs_id INTEGER NOT NULL,
            z TINYINT NOT NULL,
            m TINYINT NOT NULL,
            CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name),
            CONSTRAINT uk_gc_table_name UNIQUE (table_name),
            CONSTRAINT fk_gc_tn FOREIGN KEY (table_name) REFERENCES gpkg_contents(table_name),
            CONSTRAINT fk_gc_srs FOREIGN KEY (srs_id) REFERENCES gpkg_spatial_ref_sys(srs_id)
        );
    """)
    for row in (
        ("Undefined cartesian SRS", -1, "NONE", -1, "undefined", "undefined cartesian coordinate reference system"),
        ("Undefined geographic SRS", 0, "NONE", 0, "undefined", "undefined geographic coordinate reference system"),
        ("WGS 84 geodetic", 4326, "EPSG", 4326, CRS.from_epsg(4326).to_wkt("WKT1_GDAL"), "longitude/latitude coordinates in decimal degrees on the WGS 84 spheroid"),
    ):
        db.execute("INSERT OR IGNORE INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)", row)


def _write_feature_layer(db, table_name, description, crs_str, columns, rows, geoms, *, last_change=None):
    srs_id, srs_name, org, org_id, wkt = _resolve_gpkg_srs(crs_str)
    db.execute(
        "INSERT OR IGNORE INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)",
        (srs_name, srs_id, org, org_id, wkt, crs_str),
    )
    has_multi = any(g.geom_type == "MultiPolygon" for g in geoms)
    geom_type = "MULTIPOLYGON" if has_multi else "POLYGON"
    norm_geoms = [
        (MultiPolygon([g]) if has_multi and g.geom_type == "Polygon" else g)
        for g in geoms
    ]
    col_defs = []
    for col in columns:
        ctype = "INTEGER" if col in ("crosses_aoi_boundary", "case_crosses_aoi_boundary") else "TEXT"
        col_defs.append(f'"{col}" {ctype}')
    db.execute(f'CREATE TABLE "{table_name}" (fid INTEGER PRIMARY KEY AUTOINCREMENT, geom {geom_type}, {", ".join(col_defs)})')

    if norm_geoms:
        min_x = min(g.bounds[0] for g in norm_geoms)
        min_y = min(g.bounds[1] for g in norm_geoms)
        max_x = max(g.bounds[2] for g in norm_geoms)
        max_y = max(g.bounds[3] for g in norm_geoms)
    else:
        min_x = min_y = max_x = max_y = None

    now = last_change or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    db.execute(
        "INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
        (table_name, "features", table_name, description, now, min_x, min_y, max_x, max_y, srs_id),
    )
    db.execute(
        "INSERT INTO gpkg_geometry_columns VALUES (?,?,?,?,0,0)",
        (table_name, "geom", geom_type, srs_id),
    )
    placeholders = ", ".join(["?"] * (1 + len(columns)))
    col_names = ", ".join(['"geom"'] + [f'"{c}"' for c in columns])
    for row, g in zip(rows, norm_geoms):
        values = [_gpkg_blob(g, srs_id)] + [row[c] for c in columns]
        db.execute(f'INSERT INTO "{table_name}" ({col_names}) VALUES ({placeholders})', values)


def export_review_gpkg(bundles, p, *, scope="all", case_ids=None, last_change=None):
    role_rows, role_geoms, pair_rows, aoi_cfg, counts = _collect_rows(bundles, p, scope, case_ids)
    snap_sha = p["snapshot"]["sha256"]
    aoi_sha = aoi_cfg["sha256"] if aoi_cfg else ""
    with TemporaryDirectory(prefix="gpkg-review-export-") as tmpdir:
        out_path = Path(tmpdir) / "review_layers.gpkg"
        db = sqlite3.connect(out_path)
        try:
            _init_gpkg_schema(db)
            for role, slot, table in (
                ("primary", "alkis", "primary_review"),
                ("comparison", "osm", "comparison_review"),
            ):
                crs_str = bundles[slot][0]["provenance"]["source_crs"]
                desc = f"{role} spatial review layer ({scope} scope; original geometries preserved)"
                _write_feature_layer(db, table, desc, crs_str, REVIEW_COLUMNS, role_rows[role], role_geoms[role], last_change=last_change)

            if aoi_cfg:
                aoi_geom = shape(aoi_cfg["geometry"])
                aoi_cols = ("mode", "source_name", "crs", "crs_units", "admission_rule", "aoi_sha256", "snapshot_sha256")
                aoi_row = {
                    "mode": aoi_cfg["mode"],
                    "source_name": aoi_cfg["source_name"],
                    "crs": aoi_cfg["crs"],
                    "crs_units": aoi_cfg["crs_units"],
                    "admission_rule": aoi_cfg["admission_rule"],
                    "aoi_sha256": aoi_sha,
                    "snapshot_sha256": snap_sha,
                }
                _write_feature_layer(
                    db, "study_area_aoi", "Explicit common study area (AOI)",
                    aoi_cfg["crs"], aoi_cols, [aoi_row], [aoi_geom], last_change=last_change,
                )

            now = last_change or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

            # Non-spatial attributes table for intersecting / candidate pairs (closed over exported features)
            pair_defs = []
            for col in PAIR_COLUMNS:
                if col in ("intersection_m2", "primary_area_m2", "comparison_area_m2",
                           "primary_overlap_ratio", "comparison_overlap_ratio", "iou"):
                    ctype = "REAL"
                elif col in ("threshold_accepted", "same_case"):
                    ctype = "INTEGER"
                else:
                    ctype = "TEXT"
                pair_defs.append(f'"{col}" {ctype}')
            db.execute(f'CREATE TABLE "candidate_pairs" (id INTEGER PRIMARY KEY AUTOINCREMENT, {", ".join(pair_defs)})')
            db.execute(
                "INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("candidate_pairs", "attributes", "candidate_pairs",
                 f"Closed intersecting pairs ({scope} scope; excluded_cross_scope={counts['excluded_cross_scope_pairs']})",
                 now, None, None, None, None, None),
            )
            placeholders = ", ".join(["?"] * len(PAIR_COLUMNS))
            col_names = ", ".join(f'"{c}"' for c in PAIR_COLUMNS)
            for prow in pair_rows:
                db.execute(
                    f'INSERT INTO "candidate_pairs" ({col_names}) VALUES ({placeholders})',
                    [prow[c] for c in PAIR_COLUMNS],
                )

            # Non-spatial export_summary table recording pair totals & excluded cross-scope edges
            sum_defs = [
                f'"{col}" {"TEXT" if col in ("export_scope", "snapshot_sha256", "aoi_sha256") else "INTEGER"}'
                for col in SUMMARY_COLUMNS
            ]
            db.execute(f'CREATE TABLE "export_summary" (id INTEGER PRIMARY KEY AUTOINCREMENT, {", ".join(sum_defs)})')
            db.execute(
                "INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("export_summary", "attributes", "export_summary",
                 "Export scope, pair totals, and excluded cross-scope edge summary", now, None, None, None, None, None),
            )
            sum_row = {**counts, "snapshot_sha256": snap_sha, "aoi_sha256": aoi_sha}
            db.execute(
                f'INSERT INTO "export_summary" ({", ".join(f"{chr(34)}{c}{chr(34)}" for c in SUMMARY_COLUMNS)}) '
                f'VALUES ({", ".join(["?"] * len(SUMMARY_COLUMNS))})',
                [sum_row[c] for c in SUMMARY_COLUMNS],
            )
            db.commit()
        finally:
            db.close()
        raw = out_path.read_bytes()
    return raw, counts
