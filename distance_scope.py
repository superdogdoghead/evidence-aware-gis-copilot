"""Local point-centred distance scope over the original imported polygon topology."""
from dataclasses import dataclass
import math

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from shapely import Point, distance, transform
from shapely.errors import GEOSException

MIN_DISTANCE_M = 1
MAX_DISTANCE_M = 10_000
BOUNDARY_TOLERANCE_M = 1e-6
DISPLAY_SEGMENTS = 256
GEOGRAPHIC = "OGC:CRS84"


class DistanceError(ValueError):
    pass


def radius_valid(value):
    return type(value) in (int, float) and MIN_DISTANCE_M <= value <= MAX_DISTANCE_M


def xy_transform(source, target):
    return Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False, only_best=True)


@dataclass(frozen=True)
class Anchor:
    point: tuple
    longitude: float
    latitude: float
    metric_crs: str

    @classmethod
    def from_display(cls, point, display_crs):
        if (type(point) is not list or len(point) != 2 or
                any(type(value) not in (int, float) or not -1e8 <= value <= 1e8 for value in point)):
            raise DistanceError("Choose a finite point on the map.")
        try:
            longitude, latitude = xy_transform(display_crs, GEOGRAPHIC).transform(*point, errcheck=True)
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                raise DistanceError("The chosen point cannot be located in the analysis CRS.")
            crs = CRS.from_proj4(f"+proj=aeqd +lat_0={latitude:.16g} +lon_0={longitude:.16g} +datum=WGS84 +units=m +type=crs")
        except ProjError as exc:
            raise DistanceError("The map point cannot be reliably transformed to a local metric CRS.") from exc
        return cls(tuple(point), longitude, latitude, crs.to_string())


def distance_scope(geometries, source_crs, display_crs, anchor, radius):
    """Select by GEOS point-to-polygon distance. The drawn ring is for display."""
    if not radius_valid(radius):
        raise DistanceError("Distance must be from 1 to 10,000 metres.")
    origin = Point(0, 0)
    matched = []
    unusable = 0
    try:
        project = xy_transform(source_crs, anchor.metric_crs)
        display = xy_transform(anchor.metric_crs, display_crs)

        def project_xy(x, y):
            return project.transform(x, y, errcheck=True)

        for key, polygon in geometries:
            if polygon is None or polygon.is_empty or not polygon.is_valid:
                unusable += 1
                continue
            local = transform(polygon, project_xy, interleaved=False)
            if local.is_empty or not local.is_valid:
                unusable += 1
                continue
            gap = distance(origin, local)
            if not math.isfinite(gap):
                raise DistanceError("A projected polygon returned an unusable distance.")
            if gap <= radius + BOUNDARY_TOLERANCE_M:
                matched.append(key)
        angles = [math.tau * index / DISPLAY_SEGMENTS for index in range(DISPLAY_SEGMENTS)]
        easting, northing = display.transform(
            [radius * math.cos(angle) for angle in angles],
            [radius * math.sin(angle) for angle in angles], errcheck=True)
        ring = list(zip(easting, northing))
        if not all(math.isfinite(value) for point in ring for value in point):
            raise DistanceError("The distance ring cannot be displayed in the map CRS.")
    except (ProjError, GEOSException) as exc:
        raise DistanceError("Reliable metric transformation or distance calculation is unavailable for this layer.") from exc
    return {"keys": matched, "ring": ring, "distance": {
        "requested_metres": radius, "metric_crs": anchor.metric_crs,
        "anchor_wgs84": [anchor.longitude, anchor.latitude], "anchor_display": list(anchor.point),
        "method": "Minimum planar distance from the local anchor to the full polygon or MultiPolygon in anchor-centred WGS 84 azimuthal equidistant metres.",
        "boundary_rule": "Include distance at most radius plus 0.000001 m.",
        "tolerance_m": BOUNDARY_TOLERANCE_M, "initial_population": len(geometries),
        "matched_population": len(matched), "invalid_or_missing_geometry": unusable,
        "invalid_geometry_policy": "Exclude missing, invalid or unusable polygons; reject unavailable coordinate transformations.",
        "display_segments": DISPLAY_SEGMENTS, "display_ring_max_radial_shortfall_m": radius * (1 - math.cos(math.pi / DISPLAY_SEGMENTS)),
        "limitation": "Regional radial analysis. Original polygon vertices are transformed and edges are linearized in the metric CRS. The approximate display ring does not decide feature membership.",
    }}
