"""Read-only, stateless role/CRS metadata for the guided point/polygon workflow."""
from collections import Counter
from generic_point_review import _collection, _crs, _features
from transport import decode

MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_FIELDS = 20
MAX_NAME_BYTES = 256


def _decode_file(raw, index):
    if not isinstance(raw, str):
        raise ValueError(f"File {index + 1}: expected original UTF-8 GeoJSON text")
    try:
        data = raw.encode("utf8")
    except UnicodeError as exc:
        raise ValueError(f"File {index + 1}: invalid UTF-8 text") from exc
    if not data or len(data) > MAX_FILE_BYTES or raw.startswith("\ufeff"):
        raise ValueError(f"File {index + 1}: expected UTF-8 GeoJSON without BOM, at most 16 MiB")
    try:
        collection = _collection(decode(data), f"File {index + 1}")
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError(f"File {index + 1}: invalid GeoJSON FeatureCollection") from exc
    # The existing browser audit parses these same texts with JSON.parse and
    # reserializes them. Feature.id is the engine's only source identifier (no
    # fallback to property fields). Normalize integral float IDs like JavaScript;
    # reject unsafe integers instead of silently rounding or merging identities.
    for feature in collection["features"]:
        if not isinstance(feature, dict):
            continue
        identifier = feature.get("id")
        if type(identifier) is int or (type(identifier) is float and identifier.is_integer()):
            if abs(identifier) > 2**53 - 1:
                raise ValueError(f"File {index + 1}: numeric feature ID exceeds the safe JavaScript integer range; convert source feature IDs to text before guided review")
            feature["id"] = int(identifier)
    return collection, len(data)


def _role(collection, index):
    types = Counter()
    for feature in collection["features"]:
        if not isinstance(feature, dict) or feature.get("type") != "Feature" or "geometry" not in feature:
            raise ValueError(f"File {index + 1}: malformed feature; cannot determine a reliable role")
        geometry = feature["geometry"]
        if geometry is None:
            types["null"] += 1
            continue
        if not isinstance(geometry, dict) or not isinstance(geometry.get("type"), str):
            raise ValueError(f"File {index + 1}: malformed geometry; cannot determine a reliable role")
        types[geometry["type"]] += 1
    present = set(types) - {"null"}
    if present == {"Point"}:
        role = "point"
    elif present and present <= {"Polygon", "MultiPolygon"}:
        role = "polygon"
    else:
        raise ValueError(f"File {index + 1}: ambiguous, mixed or unsupported geometry; use expert workflow after resolving data roles")
    return role, dict(sorted(types.items()))


def _profile(collection, index, role, types):
    try:
        crs, source = _crs(collection, None)
        rows, _, _ = _features(collection, role, crs)
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"File {index + 1}: CRS or geometry validation failed; verify source CRS and use the expert override if appropriate") from exc
    invalid = Counter(row["invalid_reason"] for row in rows if row["status"] == "invalid")
    valid = len(rows) - sum(invalid.values())
    if not valid:
        raise ValueError(f"File {index + 1}: no valid geometry under the declared CRS or GeoJSON WGS84 default; verify data and CRS, use expert override only with correct metadata")
    # CRS is never inferred from coordinate ranges. If a valid role contains out-of-range
    # coordinates, retain the exact parser diagnostic; never invent a projection.
    fields = Counter()
    for feature in collection["features"]:
        props = feature.get("properties")
        if isinstance(props, dict):
            fields.update(props.keys())
    safe = [name for name in sorted(fields, key=lambda n: (-fields[n], n))
            if len(name.encode("utf8", errors="replace")) <= MAX_NAME_BYTES and not any(ord(c) < 32 or 127 <= ord(c) < 160 or 0xD800 <= ord(c) <= 0xDFFF for c in name)]
    selected = safe[:MAX_FIELDS]
    return {"role": role, "feature_count": len(rows), "crs": crs.to_string(), "crs_source": source,
            "geometry_types": types, "field_counts": {name: fields[name] for name in selected},
            "field_count_total": len(fields), "field_counts_truncated": len(selected) != len(fields),
            "valid_count": valid, "invalid_count": len(rows) - valid, "invalid_reasons": dict(sorted(invalid.items())),
            "duplicate_id_rows": sum(row["duplicate_id"] for row in rows),
            "duplicate_geometry_rows": sum(row["duplicate_geometry"] for row in rows)}


def guided_point_preflight(value):
    """Inspect two raw texts; returns metadata, never raw IDs, coordinates or values."""
    if type(value) is not dict or set(value) != {"files"} or not isinstance(value["files"], list) or len(value["files"]) != 2:
        raise ValueError("Guided preflight requires exactly two GeoJSON file texts")
    decoded = [_decode_file(raw, i) for i, raw in enumerate(value["files"])]
    if sum(size for _, size in decoded) > MAX_TOTAL_BYTES:
        raise ValueError("Combined file texts exceed 32 MiB")
    roles = [_role(collection, i) for i, (collection, _) in enumerate(decoded)]
    if {r for r, _ in roles} != {"point", "polygon"}:
        raise ValueError("Guided preflight needs one Point collection and one Polygon/MultiPolygon collection")
    profiles = [_profile(collection, i, *roles[i]) for i, (collection, _) in enumerate(decoded)]
    return {"roles": {role: i for i, (role, _) in enumerate(roles)}, "files": profiles,
            "semantic_confirmation_required": True,
            "warnings": ["Geometry type does not establish observation, representative location, or statistical grid semantics. Confirm these yourself.",
                         "CRS is read from the declaration, or WGS84 is used by the GeoJSON standard when absent; no coordinate-based inference.",
                         "Preflight counts reflect per-feature native and geographic validation only; the actual audit may exclude additional features or reject extent and projection.",
                         "Field counts indicate key presence, not completeness, value validity or semantic compatibility."]}
