"""Download bounded public NYC building point and polygon attributes for transfer review.

The point and polygon layers are two representations by the same data producer.
A deliberately withheld polygon attribute tests recovery consistency, not accuracy
against independent field measurements. Never upload or commit downloaded data.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from shapely.geometry import shape, box

BBOX = (-74.009, 40.676, -74.005, 40.679)
BASE = "https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services"
POINT = f"{BASE}/BUILDING_P_view/FeatureServer/0"
POLYGON = f"{BASE}/BUILDING_view/FeatureServer/0"
POINT_PAGE = "https://data.cityofnewyork.us/d/u9wf-3gbt"
POLYGON_PAGE = "https://data.cityofnewyork.us/d/5zhs-2jue"
METADATA = "https://github.com/CityOfNewYork/nyc-geo-metadata/blob/main/Metadata/Metadata_BuildingFootprints.md"
TERMS = "https://opendata.cityofnewyork.us/terms/"
MAX_BYTES = 5_000_000


def download(layer, geom_type):
    query = dict(where="1=1", geometry=",".join(map(str, BBOX)),
                 geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326,
                 spatialRel="esriSpatialRelIntersects",
                 outFields="OBJECTID,DOITT_ID,CONSTRUCTION_YEAR,BIN",
                 f="geojson", resultRecordCount=1000, orderByFields="DOITT_ID")
    url = f"{layer}/query?{urlencode(query)}"
    req = Request(url, headers={"User-Agent": "EvidenceAwareGISCopilot/transfer-review-public-sample"})
    with urlopen(req, timeout=40) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Unexpectedly large response")
    doc = json.loads(raw)
    features = doc.get("features")
    if doc.get("type") != "FeatureCollection" or not isinstance(features, list) or not 1 <= len(features) < 1000:
        raise ValueError("Unexpected response or truncated feature selection")
    if doc.get("exceededTransferLimit"):
        raise ValueError("Incomplete feature selection")
    output = []
    ids = set()
    extent = box(*BBOX)
    for feature in features:
        geom = feature.get("geometry")
        if not geom or geom["type"] not in geom_type:
            continue
        g = shape(geom)
        if g.is_empty or not g.is_valid or not extent.covers(g):
            continue
        props = feature["properties"]
        uid = props.get("DOITT_ID")
        if not isinstance(uid, int) or uid <= 0 or uid in ids:
            raise ValueError("Missing or repeated stable DOITT_ID")
        ids.add(uid)
        val = props["CONSTRUCTION_YEAR"]
        if val is not None and (type(val) not in (int,float) or not isfinite(val) or val != int(val)):
            raise ValueError("Construction year is not integer or null")
        output.append(dict(type="Feature", id=str(uid), geometry=geom,
                           properties={key:props[key] for key in ("OBJECTID","DOITT_ID","BIN","CONSTRUCTION_YEAR")}))
    if not output:
        raise ValueError("No valid fully-contained features")
    return dict(type="FeatureCollection", features=sorted(output, key=lambda x:int(x["id"]))), url, len(features)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def acquire(output):
    points, pt_query, pt_count = download(POINT, ("Point",))
    polygons, poly_query, poly_count = download(POLYGON, ("Polygon","MultiPolygon"))
    heldout = {f["id"]: f["properties"].pop("CONSTRUCTION_YEAR") for f in polygons["features"]}
    files = {"building-points.geojson": encode(points),
             "building-polygons-withheld.geojson": encode(polygons),
             "polygon-year-holdout.json": encode(heldout)}
    manifest = dict(
        acquired_utc=datetime.now(timezone.utc).isoformat(),
        provider="City of New York, Office of Technology and Innovation (OTI), NYC Open Data",
        source_point_dataset=POINT_PAGE, source_polygon_dataset=POLYGON_PAGE,
        metadata=METADATA, terms=TERMS,
        point_query=pt_query, polygon_query=poly_query,
        bbox_wgs84=list(BBOX), coordinate_reference="EPSG:4326, GeoJSON longitude/latitude",
        selection="Whole valid points and polygons fully inside the Brooklyn bounding envelope; no clipping or simplification",
        stable_identity="DOITT_ID, OTI's stable identifier. BIN is informative but not necessarily unique.",
        transfer_field="CONSTRUCTION_YEAR, year building construction completed; unknown when null or 0",
        response_counts=dict(points=pt_count, polygons=poly_count),
        admitted_counts=dict(points=len(points["features"]), polygons=len(polygons["features"])),
        source_unknown_year=sum(f["properties"]["CONSTRUCTION_YEAR"] in (None,0) for f in points["features"]),
        target_unknown_year=sum(v in (None,0) for v in heldout.values()),
        shared_ids=len(set(heldout).intersection(f["id"] for f in points["features"])),
        limitations=[
            "Official building point data represent polygon centroids or closest interior point; shared producer and likely shared original geometries, so no independent survey truth.",
            "Transfer source provides recorded construction year. OTI metadata says pre-2002 values are at best accurate to about a decade; unknown null or zero must not be copied as a real year.",
            "Polygon CONSTRUCTION_YEAR deliberately removed from the analysis input and kept only for independent local cross-checking.",
            "DOITT_ID matches are an existing-record consistency check, not algorithmic location ground truth.",
            "Bounding envelope intentionally excludes crossing polygons; sample does not measure citywide coverage.",
            "Live service data may change; retain these SHA-identified local copies for exact reruns.",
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
