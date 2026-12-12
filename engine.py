"""One live geometry authority for the alpha. Imported originals remain read-only."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import math

from pyproj import CRS, Transformer
from shapely import normalize, force_2d, segmentize, transform
from shapely.geometry import box
from shapely.errors import GEOSException
from pyproj.exceptions import ProjError

from ingest import inspect_file, normalized
from matching import ROLES, RULES, VERSION, evaluate, intersection_rows, passes
from relationship_scope import projected_polygons

HERE = Path(__file__).resolve().parent
BERLIN = {"alkis": "41479b23ae95456d18f8d41b6f1d53d9bfd7796fdaba6b804c75d94ccfb10046",
          "osm": "a8b877a408f5e944f1417429c688b3899339d05dff964cba23d4f815d21432b0"}
CRS84 = "OGC:CRS84"
WINDOW = (13.405, 52.538, 13.425, 52.550)
BERLIN_PROVENANCE = {
    "alkis": {"source": "Berlin ALKIS", "date": "2026-12-08T08:38:44.265Z", "license": "dl-de-zero-2.0"},
    "osm": {"source": "OpenStreetMap via Geofabrik", "date": "2026-12-07T21:21:35Z",
            "license": "© OpenStreetMap contributors · ODbL 1.0"},
}
BERLIN_FIELDS = {
    "alkis": {"bezgfk": ("Building function label", "", "Berlin WFS schema"),
              "aog": ("Above-ground storeys; verify counting convention", "storeys", "Berlin WFS schema"),
              "hoh": ("High-rise designation", "", "Berlin WFS schema"),
              "shape_area": ("Approximate building area", "m²", "Berlin WFS schema")},
    "osm": {"building": ("Building outline or type tag", "", "OSM wiki"),
            "building:levels": ("Above-ground non-roof levels", "storeys", "OSM wiki"),
            "height": ("Height; metres by convention unless an explicit unit is supplied", "m", "OSM wiki")},
}
CONCEPTS = {"use": "Building use / function", "storeys": "Storey count", "height": "Building height"}


def signature(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
                  .encode("utf-8")).hexdigest()


def geog_extent(provenance):
    bound = provenance["source_extent"]
    if bound is None:
        return None
    projector = Transformer.from_crs(provenance["source_crs"], CRS84, always_xy=True,
                                     allow_ballpark=False, only_best=True)
    return list(projector.transform_bounds(*bound, densify_pts=21, errcheck=True))


def present(value):
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def present_status(attrs, key):
    if key not in attrs:
        return "absent"
    value = attrs[key]
    return "null" if value is None else "blank" if not present(value) else "present"


def profile(dataset, native):
    geometries = Counter(normalize(force_2d(geom)).wkb for geom in native.values() if geom is not None)
    ids = Counter(json.dumps(f["source_id"], sort_keys=True) for f in dataset["features"] if f["source_id"] is not None)
    output = []
    for field in dataset["fields"]:
        name = field["name"]
        statuses, numeric = Counter(), []
        for feature in dataset["features"]:
            attrs = feature["attributes"]
            statuses[present_status(attrs, name)] += 1
            if type(attrs.get(name)) in (int, float):
                numeric.append(attrs[name])
        output.append({**field, **{k: statuses[k] for k in ("absent", "null", "blank", "present")},
                       "numeric": {"count": len(numeric), "min": min(numeric), "max": max(numeric),
                                   "median": median(numeric), "mean": math.fsum(v / len(numeric) for v in numeric)}
                                   if numeric else None})
    areas = [f["area_m2"] for f in dataset["features"] if f["area_m2"] is not None]
    return {"fields": output, "footprint_area_m2": {"min": min(areas), "max": max(areas), "median": median(areas)}
            if areas else None, "duplicate_geometry_groups": sum(n > 1 for n in geometries.values()),
            "duplicate_geometry_excess": sum(n - 1 for n in geometries.values()),
            "repeated_source_id_excess": sum(n - 1 for n in ids.values()),
            "duplicate_basis": "Exact canonical XY coordinates among admitted valid source polygons, without snapping."}


def load_layer(path, filename, layer, crs=None):
    original = []
    dataset = normalized(path, filename, layer, crs or None, capture_geometry=original)
    native = dict(original)
    fingerprints = dataset["provenance"]["fingerprint_sha256"]
    source = next((role for role, digest in BERLIN.items() if digest == fingerprints), None)
    defs = {} if source is None else {
        field: {"definition": value[0], "unit": value[1], "provenance": value[2], "basis": "", "origin": "published"}
        for field, value in BERLIN_FIELDS[source].items()
    }
    dataset["provenance"]["geographic_extent"] = geog_extent(dataset["provenance"])
    dataset["published_fields"] = defs
    dataset["publication"] = BERLIN_PROVENANCE.get(source)
    dataset["health"] = profile(dataset, native)
    dataset["berlin_role"] = source
    for feature in dataset["features"]:
        feature.pop("rings")
    return dataset, native


def layer_info(bundle):
    data = bundle[0]
    return {key: data[key] for key in ("id", "name", "layer", "format", "schema_version", "provenance",
                                       "health", "quality", "geometry_types", "publication", "published_fields")} | {
        "count": len(data["features"]), "potential_parts": sum(known_part(f["attributes"]) for f in data["features"]),
    }


def layer_identity(bundle):
    ds = bundle[0]
    return {"id": ds["id"], "layer": ds["layer"], "format": ds["format"], "version": ds["schema_version"],
            "fingerprint": ds["provenance"]["fingerprint_sha256"], "source_crs": ds["provenance"]["source_crs"],
            "count": len(ds["features"])}


def known_part(attrs):
    part = attrs.get("building:part")
    return attrs.get("bezeich") == "AX_Bauteil" or (present(part) and str(part).lower() not in ("no", "false", "0"))


def settings_for(bundles, requested):
    if isinstance(requested, dict) and requested.get("mode", "building_legacy") != "building_legacy":
        raise ValueError("Generic Explore uses the local foundation entry point.")
    if type(requested) is not dict:
        raise ValueError("Choose source scope, thresholds and field mappings.")
    preset = requested.get("preset")
    if type(preset) is not str or preset not in RULES:
        raise ValueError("Choose a supported threshold preset.")
    scopes, fields, declarations = {}, {}, {}
    for source in ROLES:
        names = {field["name"] for field in bundles[source][0]["fields"]}
        scope = requested.get("scopes", {}).get(source, {})
        mode = scope.get("mode")
        if mode not in ("uncertain", "whole", "filter"):
            raise ValueError("Set feature scope for both layers.")
        scopes[source] = {"mode": mode}
        if mode == "filter":
            name, value = scope.get("field"), scope.get("value")
            if type(name) is not str or name not in names or not isinstance(value, str) or not value.strip() or len(value) > 160:
                raise ValueError("An inclusion rule requires an existing field and a scalar value.")
            scopes[source].update(field=name, value=value.strip())
        fields[source] = {}
        for concept in CONCEPTS:
            name = requested.get("fields", {}).get(source, {}).get(concept, "")
            if type(name) is not str or (name and name not in names):
                raise ValueError("A field mapping references an unavailable source field.")
            fields[source][concept] = name
        raw = requested.get("declarations", {}).get(source, {})
        if type(raw) is not dict or set(raw) - names:
            raise ValueError("A field definition references an unavailable source field.")
        declarations[source] = {}
        for name, entry in raw.items():
            if type(entry) is not dict or set(entry) - {"origin"} != {"definition", "unit", "provenance", "basis"}:
                raise ValueError("Field declarations need definition, unit, provenance and comparability basis.")
            if any(type(v) is not str or len(v) > 280 for v in entry.values()) or not entry["definition"].strip() or not entry["provenance"].strip():
                raise ValueError("Enter a concise definition and its source for every declaration.")
            declarations[source][name] = {k: v.strip() for k, v in entry.items()} | {"origin": "user declaration"}
    return {"preset": preset, "scopes": scopes, "fields": fields, "declarations": declarations}


def projectors(bundles, berlin):
    available = [ds[0]["provenance"]["geographic_extent"] for ds in bundles.values()
                 if ds[0]["provenance"]["geographic_extent"]]
    if not available:
        raise ValueError("There are no footprints with a geographic extent.")
    extent = [min(x[0] for x in available), min(x[1] for x in available),
              max(x[2] for x in available), max(x[3] for x in available)]
    if not all(map(math.isfinite, extent)) or extent[2] - extent[0] > 30 or extent[3] - extent[1] > 25:
        raise ValueError("The combined layers exceed the supported regional extent. Check CRS declarations and scope.")
    if berlin:
        return "EPSG:25833", WINDOW
    lon, lat = ((extent[i] + extent[i + 2]) / 2 for i in range(2))
    return f"+proj=laea +lat_0={lat:.7f} +lon_0={lon:.7f} +datum=WGS84 +units=m +type=crs", None


def select_geometries(bundles, settings, crs, window, *, exclude_building_parts=True):
    geoms, records, omissions = {}, {}, {}
    for source, (ds, native) in bundles.items():
        scope = settings["scopes"][source]
        state = Counter()
        admitted = []
        raw = {f["key"]: f for f in ds["features"]}
        from_crs = ds["provenance"]["source_crs"]
        for key, feature in raw.items():
            attrs = feature["attributes"]
            if feature["geometry_status"] != "valid":
                state[feature["geometry_status"]] += 1
            elif exclude_building_parts and known_part(attrs):
                state["known_part"] += 1
            elif scope["mode"] == "filter" and (not present(attrs.get(scope["field"])) or
                    type(attrs[scope["field"]]) not in (str, int, float, bool) or str(attrs[scope["field"]]).strip() != scope["value"]):
                state["scope_filter"] += 1
            else:
                admitted.append((key, native[key]))
        if window:
            # Preserve the frozen EPSG:25833 vertex transforms and membership exactly.
            xy = Transformer.from_crs(from_crs, crs, always_xy=True).transform
            polygons = [(key, geom if CRS.from_user_input(from_crs) == CRS.from_user_input(crs)
                         else transform(geom, xy, interleaved=False)) for key, geom in admitted]
            wgs = Transformer.from_crs(crs, CRS84, always_xy=True).transform
            boundary = box(*window)
            valid = []
            for key, geom in polygons:
                if not geom.is_valid or geom.is_empty or geom.area <= 0:
                    state["shared_projection"] += 1
                elif not boundary.covers(transform(geom.representative_point(), wgs, interleaved=False)):
                    state["outside_window"] += 1
                else:
                    valid.append((key, geom))
            polygons = valid
        else:
            polygons = projected_polygons(admitted, from_crs, crs)
            polygons = [(key, geom) for key, geom in polygons if geom.area > 0]
            state["shared_projection"] += len(admitted) - len(polygons)
        geoms[source] = dict(polygons)
        records[source] = raw
        omissions[source] = dict(state)
    return geoms, records, omissions


def union_bounds(shapes):
    rows = [geom.bounds for geom in shapes]
    if not rows:
        return None
    return [min(b[0] for b in rows), min(b[1] for b in rows), max(b[2] for b in rows), max(b[3] for b in rows)]


def drawing(geom):
    return [[[list(point[:2]) for point in ring.coords] for ring in [poly.exterior, *poly.interiors]]
            for poly in ([geom] if geom.geom_type == "Polygon" else geom.geoms)]


def compare(bundles, requested):
    if set(bundles) != set(ROLES):
        raise ValueError("Load a primary and a comparison dataset first.")
    settings = settings_for(bundles, requested)
    berlin = all(bundles[s][0]["berlin_role"] == s for s in ROLES)
    crs, window = projectors(bundles, berlin)
    geoms, records, omissions = select_geometries(bundles, settings, crs, window)
    bounds_by = {s: union_bounds(geoms[s].values()) for s in ROLES}
    extent = union_bounds([box(*value) for value in bounds_by.values() if value])
    if not extent or not all(geoms[s] for s in ROLES):
        raise ValueError("Each layer needs at least one valid polygon under the selected inclusion rule.")
    shared_window = (transform(segmentize(box(*window), 0.00025),
                               Transformer.from_crs(CRS84, crs, always_xy=True).transform, interleaved=False)
                     if window else None)
    edge_geoms = {s: shared_window if window else box(*bounds_by[s]) for s in ROLES}
    footprints = {}
    definitions = {}
    for source in ROLES:
        definitions[source] = bundles[source][0]["published_fields"] | settings["declarations"][source]
        other = "osm" if source == "alkis" else "alkis"
        footprints[source] = {}
        boundary = edge_geoms[source]
        for key, geom in geoms[source].items():
            record = records[source][key]
            edge = not boundary.covers(geom) or geom.distance(boundary.boundary) < 20
            if not window:
                edge = edge or not edge_geoms[other].covers(geom)
            footprints[source][key] = {
                "shape": drawing(geom), "area": geom.area, "edge": edge,
                "source_id": record["source_id"], "attributes": record["attributes"],
                "geometry_status": record["geometry_status"],
            }
            # A combined map includes all eligible footprints and traces their local keys.
    sort_keys = {s: {uid: (str(records[s][uid]["source_id"]), uid) for uid in geoms[s]} for s in ROLES}
    pairs = intersection_rows(geoms["alkis"], geoms["osm"])
    outcomes = {}
    for preset, rule in RULES.items():
        if preset == settings["preset"]:
            groups, membership, summary = evaluate(geoms, sort_keys, pairs, rule)
            outcomes[preset] = summary
        else:
            outcomes[preset] = evaluate(geoms, sort_keys, pairs, rule)[2]
    selected = RULES[settings["preset"]]
    by_case, overlaps = defaultdict(list), defaultdict(list)
    for pair in pairs:
        pair["accepted"] = passes(pair, selected)
        for source in ROLES:
            overlaps[source, pair[source]].append(pair)
        if pair["accepted"]:
            by_case[membership["alkis"][pair["alkis"]]].append(pair)

    feature_case = {s: dict(membership[s]) for s in ROLES}
    cases = []

    def add(key, status, kind, members, rows):
        rows = sorted(rows, key=lambda p: (-p["iou"], p["alkis"], p["osm"]))
        box_ = union_bounds([geoms[s][uid] for s in ROLES for uid in members[s]])
        cases.append({"key": key, "status": status, "classification": kind, "members": members,
                      "pairs": rows, "bounds": box_,
                      "edge": any(footprints[s][uid]["edge"] for s in ROLES for uid in members[s])})

    for key, kind, members in groups:
        rows = by_case[key]
        status = "complex" if kind != "one_to_one" else "weak" if rows[0]["iou"] < .5 else "ordinary"
        add(key, status, kind, members, rows)
    for s in ROLES:
        for uid in sorted(set(geoms[s]) - membership[s].keys(), key=sort_keys[s].get):
            key = ("A:" if s == "alkis" else "B:") + uid
            feature_case[s][uid] = key
            candidates = overlaps[s, uid]
            add(key, f"{s}-only", "no_candidate", {role: [uid] if s == role else [] for role in ROLES},
                [max(candidates, key=lambda p: p["iou"])] if candidates else [])
    meta = {"algorithm": VERSION, "analysis_crs": crs, "study_window_crs84": window,
            "settings": settings, "rule": selected, "sources": {s: layer_identity(bundles[s]) for s in ROLES},
            "extent_by_source": bounds_by, "eligibility_exclusions": omissions,
            "eligibility": "Valid polygon XY; known ALKIS/OSM part tags excluded; configured scope applied; no repair or snapping.",
            "coverage_limit": ("Shared research window for the frozen inputs; individual survey dates still unverified." if window else
                               "No verified shared acquisition window. Eligibility uses imported scope; extents describe supplied geometry only."),
            "edge_limit": ("Geometry crosses or is within 20 m of the fixed window boundary." if window else
                           "Extent-based cue only: at or within 20 m of its source extent edge, or partly outside the other extent."),
            "field_definitions_revision": signature(definitions),
            "public_dates": {s: bundles[s][0]["publication"] for s in ROLES},
            "public_field_definitions": {s: {k: {"definition": entry["definition"], "unit": entry["unit"]}
                for k, entry in bundles[s][0]["published_fields"].items() if k in settings["fields"][s].values()} for s in ROLES}}
    return {"fingerprint": signature(meta), "metadata": meta, "cases": cases, "features": footprints,
            "featureCase": feature_case, "outcomes": outcomes, "counts": dict(Counter(c["status"] for c in cases)),
            "bounds": extent, "window": drawing(shared_window) if shared_window else [], "context": [],
            "definitions": definitions, "pairs": pairs}
