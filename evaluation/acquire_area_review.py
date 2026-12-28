"""Download bounded public 2020 Census support polygons for a local allocation review.

Not a fixture of ground-truth target populations. Both layers retain whole source
geometries; the bbox selects whole features, not a crop. Expected unmatched portions
remain a residual. No credentials, uploads, AI services, or raw data committed.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BBOX = (-74.009, 40.676, -74.005, 40.679)
BASE = "https://tigerweb.geo.census.gov/arcgis/rest/services/Census2020"
SOURCE = f"{BASE}/tigerWMS_Census2020/MapServer/6"
TARGET = f"{BASE}/Legislative/MapServer/3"
GLOSSARY = "https://tigerweb.geo.census.gov/tigerwebmain/TIGERweb_attribute_glossary.html"
CITATION = "https://www.census.gov/about/policies/citation.html"
MAX_BYTES = 5_000_000


def download(layer, fields):
    query = dict(where="STATE='36' AND COUNTY='047'",
                 geometry=",".join(map(str, BBOX)), geometryType="esriGeometryEnvelope",
                 inSR=4326, outSR=4326, spatialRel="esriSpatialRelIntersects",
                 outFields=",".join(fields), f="geojson", resultRecordCount=100,
                 orderByFields="GEOID")
    url = f"{layer}/query?{urlencode(query)}"
    req = Request(url, headers={"User-Agent": "EvidenceAwareGISCopilot/area-review-public-sample"})
    with urlopen(req, timeout=40) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Unexpectedly large response")
    doc = json.loads(raw)
    features = doc.get("features")
    if doc.get("type") != "FeatureCollection" or not isinstance(features, list) or not 1 <= len(features) < 100:
        raise ValueError("Unexpected response or truncated feature selection")
    if doc.get("exceededTransferLimit"):
        raise ValueError("Incomplete feature selection")
    output = []
    ids = set()
    for feature in features:
        props = feature["properties"]
        uid = props.get("GEOID")
        if not isinstance(uid, str) or not uid or uid in ids:
            raise ValueError("Missing or repeated source GEOID")
        ids.add(uid)
        geom = feature["geometry"]
        if not geom or geom["type"] not in ("Polygon", "MultiPolygon"):
            raise ValueError("Non-polygon in response")
        preserved = {key: props[key] for key in fields}
        if "POP100" in fields:
            value = preserved["POP100"]
            if type(value) not in (int, float) or not isfinite(value) or value < 0 or value != int(value):
                raise ValueError("Unusable additive census count")
        output.append(dict(type="Feature", id=uid, geometry=geom, properties=preserved))
    return dict(type="FeatureCollection", features=sorted(output, key=lambda x: x["id"])), url


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def acquire(output):
    sources, src_query = download(SOURCE, ["GEOID", "NAME", "POP100"])
    targets, tgt_query = download(TARGET, ["GEOID", "NAME"])
    population = sum(f["properties"]["POP100"] for f in sources["features"])
    files = {"census-tracts.geojson": encode(sources), "voting-districts.geojson": encode(targets)}
    manifest = dict(
        acquired_utc=datetime.now(timezone.utc).isoformat(),
        provider="U.S. Census Bureau; Census 2020 TIGERweb",
        data_access_and_citation=CITATION,
        field_glossary=GLOSSARY,
        boundary_vintage="January 1, 2020",
        source_layer=SOURCE, target_layer=TARGET,
        source_query=src_query, target_query=tgt_query,
        bbox_wgs84=list(BBOX), coordinate_reference="EPSG:4326, GeoJSON longitude/latitude",
        selection="Kings County, NY, whole geometries intersecting bounding envelope; no clipping or simplification",
        source_value="POP100: Decennial Population Count (100%); additive person count",
        source_population=population,
        source_geoids=[f["id"] for f in sources["features"]],
        target_geoids=[f["id"] for f in targets["features"]],
        limitations=[
            "Illustrative area-weighted estimates under the uniform-density assumption, not measured target population.",
            "Target POP100 intentionally omitted: sample is incomplete coverage, not an accuracy benchmark.",
            "Uncovered source-area residual must remain unresolved; do not normalize it away.",
            "The Census Bureau is the source of the original data, not the author or endorser of derived estimates.",
            "No raw source data uploaded or committed; explicit local download only."
        ],
        sha256={k:sha(v) for k,v in files.items()})
    output.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        dest = output / name
        if dest.exists() and dest.read_bytes() != data:
            raise ValueError(f"{name} already exists with different content; use a new directory")
    for name, data in files.items():
        (output / name).write_bytes(data)
    (output / "manifest.json").write_bytes(encode(manifest))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Local output directory, not committed to git")
    args = parser.parse_args()
    print(json.dumps(acquire(args.output), indent=2))
