"""Project bounded display-only line context into the active LAEA frame."""

from hashlib import sha256
from math import isfinite

from pyproj import Transformer
from pyproj.exceptions import ProjError
from shapely import box, transform
from shapely.errors import GEOSException
from shapely.geometry import LineString

from ingest import IngestError, decode

MAX_CONTEXT_BYTES = 3 * 1024 * 1024
MAX_LINES = 10000
MAX_CONTEXT_VERTICES = 60000
ARTERIAL = {"motorway", "trunk", "primary", "secondary"}
STREET = {"tertiary", "residential", "unclassified", "living_street", "service"}
WATER = {"river", "canal", "stream", "drain"}

# Recorded fingerprints distinguish the bundled fictional fixture from the private,
# source-traced Geofabrik Beijing derivative. Neither trusts a file's self-label.
KNOWN_CONTEXTS = {
    "6df82e9648fb5f1a3ef5195d1059dfff2bdf7c490c460004f6816ef05f350f75":
        {"kind": "fictional", "label": "Fictional map context"},
    "c6ad4fbdfe67c97fbb5712a5b68a2d113ad2ad8dc68931a0db5283c0710ebb87":
        {"kind": "osm_verified", "label": "Geofabrik Beijing · 2026-12-04"},
}


def context_provenance(raw):
    return KNOWN_CONTEXTS.get(sha256(raw).hexdigest())


def line_category(properties):
    waterway = properties.get("waterway")
    highway = properties.get("highway")
    if isinstance(waterway, str) and waterway in WATER:
        return "waterway"
    if isinstance(highway, str):
        if highway.removesuffix("_link") in ARTERIAL:
            return "arterial"
        if highway in STREET:
            return "street"
    return None


def line_parts(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "LineString":
        yield geometry
    elif geometry.geom_type in {"GeometryCollection", "MultiLineString"}:
        for part in geometry.geoms:
            yield from line_parts(part)


def project_context(raw, display_crs, extent):
    """Return rounded line paths only. The caller supplies verified display metadata."""
    if not extent or not all(isfinite(value) for value in extent):
        raise IngestError("Open a primary polygon layer with a usable map extent.")
    doc = decode(raw)
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        raise IngestError("Choose a GeoJSON FeatureCollection using WGS 84 longitude and latitude.")
    if "crs" in doc:
        raise IngestError("Re-export as standard WGS 84 GeoJSON without a legacy CRS member.")
    features = doc["features"]
    if not features or len(features) > MAX_LINES:
        raise IngestError(f"Choose an extract with 1 to {MAX_LINES:,} features.")

    source_lines = []
    vertex_count = 0
    bounds = [180, 90, -180, -90]
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise IngestError("The context contains an invalid GeoJSON feature.")
        properties = feature.get("properties")
        category = line_category(properties) if isinstance(properties, dict) else None
        if category is None:
            continue
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in ("LineString", "MultiLineString"):
            raise IngestError("Use LineString or MultiLineString for the supported road and waterway tags.")
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list) or not coordinates:
            raise IngestError("Each context line must have at least two positions.")
        lines = [coordinates] if geometry["type"] == "LineString" else coordinates
        for line in lines:
            if not isinstance(line, list) or len(line) < 2:
                raise IngestError("Each context line must have at least two positions.")
            vertex_count += len(line)
            if vertex_count > MAX_CONTEXT_VERTICES or len(source_lines) >= MAX_LINES:
                raise IngestError("Use a smaller road and waterway extract.", "size_limit")
            for point in line:
                if (not isinstance(point, list) or len(point) != 2 or
                        any(type(value) not in (int, float) for value in point) or
                        not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90)):
                    raise IngestError("Use finite two-dimensional WGS 84 longitude/latitude positions.")
                x, y = point
                bounds = [min(bounds[0], x), min(bounds[1], y), max(bounds[2], x), max(bounds[3], y)]
            source_lines.append((category, line))
    if not source_lines:
        raise IngestError("The extract contains no supported OSM highway or waterway tags.")
    if bounds[2] - bounds[0] > 30 or bounds[3] - bounds[1] > 25:
        raise IngestError("Use a regional context extract within 30° longitude and 25° latitude that does not cross the antimeridian.")

    xmin, ymin, xmax, ymax = extent
    pad = min(2000, max(200, 0.1 * max(xmax - xmin, ymax - ymin)))
    clip = box(xmin - pad, ymin - pad, xmax + pad, ymax + pad)
    transformer = Transformer.from_crs("OGC:CRS84", display_crs, always_xy=True)

    def xy(x, y):
        return transformer.transform(x, y, errcheck=True)

    groups = {}
    try:
        for category, coordinates in source_lines:
            if len(set(map(tuple, coordinates))) < 2:
                continue
            line = transform(LineString(coordinates), xy, interleaved=False)
            for part in line_parts(line.intersection(clip).simplify(0.8)):
                groups.setdefault(category, []).append([round(value, 2) for pt in part.coords for value in pt])
    except (ProjError, GEOSException) as exc:
        raise IngestError("The road or waterway coordinates cannot be projected reliably.") from exc
    if not groups:
        raise IngestError("No supported roads or waterways overlap the primary layer's local map extent.")
    return groups
