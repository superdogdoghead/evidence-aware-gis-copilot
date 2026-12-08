"""Evaluate one directional polygon intersection in the primary map's common CRS."""
import math

from pyproj.exceptions import ProjError
from shapely import STRtree, transform
from shapely.errors import GEOSException

from distance_scope import GEOGRAPHIC, xy_transform
from ingest import display_rings


class RelationshipError(ValueError):
    pass


def projected_polygons(geometries, source_crs, calculation_crs):
    """Reuse the importer's WGS 84 intermediate and original polygon topology."""
    try:
        geographic = xy_transform(source_crs, GEOGRAPHIC)
        projected = xy_transform(GEOGRAPHIC, calculation_crs)

        def project(x, y):
            lon, lat = geographic.transform(x, y, errcheck=True)
            return projected.transform(lon, lat, errcheck=True)

        polygons = []
        for key, polygon in geometries:
            if polygon is None or polygon.is_empty or not polygon.is_valid:
                continue
            local = transform(polygon, project, interleaved=False)
            if not all(math.isfinite(value) for value in local.bounds):
                raise RelationshipError("The projection is unavailable for part of the layer.")
            if not local.is_empty and local.is_valid:
                polygons.append((key, local))
        return polygons
    except (ProjError, GEOSException) as exc:
        raise RelationshipError("The layers cannot be reliably transformed to a shared calculation CRS.") from exc


def reference_paths(polygons):
    if not polygons:
        return {"paths": [], "extent": None}
    bounds = [polygon.bounds for _, polygon in polygons]
    extent = [min(row[0] for row in bounds), min(row[1] for row in bounds),
              max(row[2] for row in bounds), max(row[3] for row in bounds)]
    return {"paths": [display_rings(polygon) for _, polygon in polygons], "extent": extent}


def intersect_polygons(primary, reference):
    """Use a bbox index followed by exact GEOS intersects and emit one key per primary feature."""
    try:
        index = STRtree([polygon for _, polygon in reference])
        other = index.geometries
        matched = []
        for key, polygon in primary:
            if any(polygon.intersects(other[i]) for i in index.query(polygon)):
                matched.append(key)
        return matched
    except GEOSException as exc:
        raise RelationshipError("The local intersection operation failed on the transformed polygons.") from exc
