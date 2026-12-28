"""Presentation-only local geographic reference lines/points. No network, no evidence mutation."""
from math import isfinite
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

MAX_FEATURES = 10000
MAX_VERTICES = 100000
CRS84 = "OGC:CRS84"


def _position(value):
    if not isinstance(value, list) or len(value) not in (2,3) or any(type(v) not in (int,float) or not isfinite(v) for v in value):
        raise ValueError("Reference context requires valid finite WGS84 coordinates")
    x,y = value[:2]
    if not -180 <= x <= 180 or not -90 <= y <= 90:
        raise ValueError("Reference context requires WGS84 longitude / latitude coordinates")
    return x,y


def _label(feature):
    properties = feature.get("properties") or {}
    if not isinstance(properties, dict):
        raise ValueError("Reference properties must be an object")
    name = properties.get("name", "")
    return name[:160] if isinstance(name,str) else ""


def project_reference(doc, analysis_crs):
    if not isinstance(doc,dict) or doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"),list):
        raise ValueError("Reference must be a WGS84 GeoJSON FeatureCollection")
    if "crs" in doc:
        declared = doc["crs"]
        try:
            if declared.get("type") != "name" or CRS.from_user_input(declared["properties"]["name"]).to_epsg() != 4326 and declared["properties"]["name"] not in (CRS84,"urn:ogc:def:crs:OGC:1.3:CRS84"):
                raise ValueError()
        except (AttributeError,KeyError,TypeError,ValueError,ProjError):
            raise ValueError("Reference must be WGS84 GeoJSON (longitude / latitude)") from None
    if not 0 < len(doc["features"]) <= MAX_FEATURES:
        raise ValueError("Reference feature count must be between 1 and 10000")
    transformer = Transformer.from_crs(CRS84, analysis_crs, always_xy=True, allow_ballpark=False, only_best=True)
    lines,points = [],[]
    vertices = 0
    def project(p):
        nonlocal vertices
        vertices += 1
        if vertices > MAX_VERTICES:
            raise ValueError("Reference exceeds 100000 vertices")
        x,y = _position(p)
        try:
            out = transformer.transform(x,y,errcheck=True)
        except ProjError:
            raise ValueError("Reference lies outside the supported local projection") from None
        if not all(map(isfinite,out)):
            raise ValueError("Reference lies outside the supported local projection")
        return list(out)
    for feature in doc["features"]:
        if not isinstance(feature,dict) or feature.get("type") != "Feature" or not isinstance(feature.get("geometry"),dict):
            raise ValueError("Reference requires valid LineString / MultiLineString / Point features")
        g=feature["geometry"];kind=g.get("type");coords=g.get("coordinates");name=_label(feature)
        if kind == "Point":
            points.append({"xy":project(coords),"name":name})
        elif kind in ("LineString","MultiLineString"):
            groups=[coords] if kind=="LineString" else coords
            if not isinstance(groups,list) or not groups:
                raise ValueError("Reference requires valid nonempty lines")
            for group in groups:
                if not isinstance(group,list) or len(group)<2:
                    raise ValueError("Reference requires valid nonempty lines")
                lines.append({"xy":[project(p) for p in group],"name":name})
        else:
            raise ValueError("Reference supports only LineString / MultiLineString / Point")
    return {"analysis_crs":analysis_crs,"lines":lines,"points":points,"feature_count":len(doc["features"]),"vertices":vertices}


def map_location(centre, bounds, analysis_crs):
    for seq,n in ((centre,2),(bounds,4)):
        if not isinstance(seq,list) or len(seq)!=n or any(type(v) not in (int,float) or not isfinite(v) for v in seq):
            raise ValueError("Invalid map location")
    if bounds[0]>=bounds[2] or bounds[1]>=bounds[3]:
        raise ValueError("Invalid map bounds")
    t=Transformer.from_crs(analysis_crs,CRS84,always_xy=True,allow_ballpark=False,only_best=True)
    try:
        xy=t.transform(*centre,errcheck=True)
        ext=t.transform_bounds(*bounds,densify_pts=21,errcheck=True)
    except ProjError:
        raise ValueError("Map centre / extent is outside the regional projection") from None
    if not all(map(isfinite,(*xy,*ext))):
        raise ValueError("Map centre / extent is outside the regional projection")
    return {"centre":list(xy),"bounds":list(ext),"analysis_crs":analysis_crs}