"""Reconstruct documented axis-aligned square statistical support, not observations.

No coordinate inference, interpolation, or modification of original values.
Native XY coordinates use explicitly confirmed projected metre CRS.
"""
from decimal import Decimal
import hashlib
import json
import re
from pyproj import Transformer
from pyproj.exceptions import ProjError
from generic_point_review import _collection, _crs, _json, _sha, _number, WGS84

LIMIT = 10000
MAX_FILE = 8 * 1024 * 1024
SCHEMA = "documented-grid-support/1"


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _decimal(value, label):
    # Decimal arithmetic validates the lattice without rounding or snapping points.
    if not ((_number(value) or (isinstance(value, Decimal) and value.is_finite())) and abs(value) <= 1e9):
        raise ValueError(f"{label}: finite numeric value within ±1e9 metres required")
    d = Decimal(str(value))
    if d.as_tuple().exponent < -6:
        raise ValueError(f"{label}: at most six decimal places in metres supported")
    return d


def _setting_decimal(value, label):
    if isinstance(value, str):
        if not re.fullmatch(r'[+-]?(?:\d{1,10}(?:\.\d{1,6})?|\.\d{1,6})', value.strip()):
            raise ValueError(f'{label}: enter a decimal number with at most six fractional digits')
        value = Decimal(value.strip())
    return _decimal(value, label)


def reconstruct_grid(raw, config):
    if not isinstance(raw, str) or not 0 < len(raw.encode("utf-8")) <= MAX_FILE:
        raise ValueError("Provide original UTF-8 GeoJSON text up to 8 MiB")
    try:
        doc = json.loads(raw, object_pairs_hook=_unique_pairs)
        precise_doc = json.loads(raw, object_pairs_hook=_unique_pairs, parse_float=Decimal)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid or ambiguous JSON: " + str(exc)) from exc
    if isinstance(doc, dict) and doc.get("schema") == "documented-grid-csv/1":
        from generic_grid_csv import convert_csv
        converted = convert_csv(doc, config, reconstruct_grid)
        evidence = converted["evidence"]
        evidence["source_raw_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        evidence["sha256"] = _sha(evidence)
        converted["evidence_json"] = _json(evidence)
        return converted
    doc = _collection(doc, "Grid points")
    if not 0 < len(doc["features"]) <= LIMIT:
        raise ValueError("Use 1–10000 points per local grid support reconstruction")
    required = {"crs", "size_m", "origin_x", "origin_y", "position", "metadata_reference", "confirmed"}
    if not isinstance(config, dict) or set(config) != required or config["confirmed"] is not True:
        raise ValueError("Explicit documented grid definition and confirmation required")
    if not isinstance(config["crs"], str) or not config["crs"].strip():
        raise ValueError("Explicit projected metre CRS required; no CRS inference")
    if not isinstance(config["metadata_reference"], str) or not 1 <= len(config["metadata_reference"].strip()) <= 500:
        raise ValueError("Enter a metadata citation or source specification")
    crs, _ = _crs(doc, config["crs"])
    if (not crs.is_projected or len(crs.axis_info) != 2 or
        any(a.unit_conversion_factor != 1 for a in crs.axis_info) or
        {a.direction for a in crs.axis_info} != {"east", "north"}):
        raise ValueError("Use a projected CRS with easting/northing axes in metres")
    x0 = _setting_decimal(config["origin_x"], "Origin easting")
    y0 = _setting_decimal(config["origin_y"], "Origin northing")
    size = _setting_decimal(config["size_m"], "Cell size")
    if not Decimal("0.001") <= size <= Decimal("100000"):
        raise ValueError("Cell size must be between 0.001 and 100000 metres")
    if config["position"] not in ("center", "lower_left"):
        raise ValueError("Choose documented center or lower-left point convention")
    offset = size / 2 if config["position"] == "center" else Decimal(0)
    # Half-micro precision may arise from odd micrometre cell sizes. Exact native
    # Cartesian corners use the same decimal expression for shared boundaries.
    cells, rows, keys, ids = [], [], set(), set()
    to_wgs = Transformer.from_crs(crs, WGS84, always_xy=True, allow_ballpark=False)
    for i, feature in enumerate(doc["features"], 1):
        label = f"Point row {i}"
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(label + ": expected GeoJSON Feature")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") != "Point":
            raise ValueError(label + ": expected Point geometry")
        xy = geometry.get("coordinates")
        if not isinstance(xy, list) or len(xy) != 2:
            raise ValueError(label + ": expected exactly two XY coordinates")
        x, y = [_decimal(v, label) for v in precise_doc["features"][i-1]["geometry"]["coordinates"]]
        dx, dy = x - offset - x0, y - offset - y0
        if dx % size or dy % size:
            raise ValueError(label + ": off documented grid lattice; no snapping performed")
        col, row = int(dx / size), int(dy / size)
        if (col, row) in keys:
            raise ValueError(label + ": duplicate grid cell")
        keys.add((col, row))
        sid = feature.get("id")
        if sid is not None:
            if type(sid) not in (str, int, float) or (type(sid) is int and abs(sid) > 2**53-1):
                raise ValueError(label + ": ID must be text or safe numeric identifier")
            identity = _json(sid)
            if identity in ids:
                raise ValueError(label + ": duplicate source ID")
            ids.add(identity)
        props = feature.get("properties")
        if props is not None and not isinstance(props, dict):
            raise ValueError(label + ": properties must be an object or null")
        xmin, ymin = x0+col*size, y0+row*size
        xmax, ymax = xmin+size, ymin+size
        a, b, c, d = map(float, [xmin, ymin, xmax, ymax])
        if not a < c or not b < d:
            raise ValueError(label + ": cell collapsed at float precision")
        try:
            lons, lats = to_wgs.transform([a,c,c,a],[b,b,d,d],errcheck=True)
            if not all(-180 <= lon <= 180 and -90 <= lat <= 90 for lon,lat in zip(lons,lats)):
                raise ValueError(label + ": projected cell has invalid geographic bounds")
        except ProjError as exc:
            raise ValueError(label + ": invalid coordinates in declared CRS") from exc
        cell = {"type":"Feature", "properties":props,
                "geometry":{"type":"Polygon", "coordinates":[[[a,b],[c,b],[c,d],[a,d],[a,b]]]}}
        if "id" in feature:
            cell["id"] = sid
        cells.append(cell)
        rows.append({"row":i,"original_id":sid,"source_xy":xy,"grid_column":col,"grid_row":row,
                     "native_bounds_xy":[a,b,c,d]})
    # Explicit native legacy CRS is intentionally NOT RFC 7946 longitude/latitude.
    geo = {"type":"FeatureCollection","crs":{"type":"name","properties":{"name":crs.to_string()}},"features":cells}
    evidence = {"schema":SCHEMA,"config":config,"native_crs":crs.to_string(),
                "source_raw_sha256":hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                "source_canonical_sha256":_sha(doc),"support_canonical_sha256":_sha(geo),
                "input_count":len(rows),"cell_count":len(cells),"rows":rows,
                "limitations":["Grid metadata is user-confirmed, not independently authenticated.",
                    "Square supports reconstructed at documented native XY; no missing cells filled.",
                    "Properties are retained, not validated as additive totals or point observations.",
                    "Projected legacy-CRS GeoJSON is not RFC 7946 longitude/latitude; import with declared CRS.",
                    "No position or population accuracy claim; later allocation remains a model."]}
    evidence["sha256"] = _sha(evidence)
    # Preserve server-side numeric JSON representation; browser downloads raw strings.
    return {"evidence":evidence,"evidence_json":_json(evidence),
            "support_json":_json(geo)}
