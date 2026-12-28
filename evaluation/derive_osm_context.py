"""Derive local OSM reference lines and tagged representative points from a bounded map XML.
No network calls. Input is an existing `acquire_nyc_review.py` download, not a
new scrape. Keep original manifest and source XML for provenance; ODbL 1.0.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from shapely.geometry import LineString, Point, box, mapping

LICENSE = "© OpenStreetMap contributors — ODbL 1.0"
ATTRIBUTION = "https://www.openstreetmap.org/copyright"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def derive(source, manifest, out):
    manifest_data = json.loads(manifest.read_text(encoding="utf8"))
    extent = manifest_data["extent_wgs84"]
    recorded = next(s for s in manifest_data["sources"] if s["file"] == source.name)
    if digest(source) != recorded["sha256"]:
        raise ValueError("Source does not match acquisition manifest")
    bounds = box(*extent)
    root = ET.parse(source).getroot()
    nodes = {n.attrib["id"]: (float(n.attrib["lon"]), float(n.attrib["lat"])) for n in root.findall("node")}
    tags = lambda n: {t.attrib["k"]: t.attrib["v"] for t in n.findall("tag")}
    features, points = [], []
    for way in root.findall("way"):
        t = tags(way)
        refs = [nd.attrib["ref"] for nd in way.findall("nd")]
        if "highway" not in t or len(refs) < 2 or not all(i in nodes for i in refs):
            continue
        clipped = LineString([nodes[i] for i in refs]).intersection(bounds)
        lines = [clipped] if clipped.geom_type == "LineString" else list(getattr(clipped, "geoms", []))
        for i, line in enumerate(lines):
            if line.geom_type != "LineString" or line.is_empty or line.length == 0:
                continue
            features.append({"type":"Feature", "id":f"way/{way.attrib['id']}/{i}",
                             "properties":{"osm_way_id":way.attrib["id"], **{k:t[k] for k in ("highway","name") if k in t}},
                             "geometry":mapping(line)})
    for n in root.findall("node"):
        t = tags(n)
        g = Point(nodes[n.attrib["id"]])
        if not bounds.covers(g):
            continue
        # Keep place names / named public features for visual reference, not all furniture.
        if t.get("name") and any(k in t for k in ("place", "amenity", "shop", "leisure", "tourism")):
            features.append({"type":"Feature", "id":f"node/{n.attrib['id']}",
                             "properties":{"osm_node_id":n.attrib["id"], "name":t["name"]}, "geometry":mapping(g)})
        if any(k in t for k in ("entrance","amenity","shop","addr:housenumber")):
            # Real OSM tagged nodes, not fabricated centroids or verified survey observations.
            keep = ("entrance","amenity","shop","addr:housenumber","addr:street","name")
            points.append({"type":"Feature", "id":f"node/{n.attrib['id']}",
                           "properties":{"osm_node_id":n.attrib["id"], **{k:t[k] for k in keep if k in t}},
                           "geometry":mapping(g)})
    out.mkdir(parents=True,exist_ok=False)
    def save(name, rows):
        p = out/name
        p.write_text(json.dumps({"type":"FeatureCollection", "attribution":LICENSE,
                                 "features":rows},ensure_ascii=False),encoding="utf8")
        return {"file":name,"sha256":digest(p),"features":len(rows)}
    result = {"source":recorded,"acquired_utc":manifest_data["acquired_utc"],"extent_wgs84":extent,
              "attribution":LICENSE,"license_url":ATTRIBUTION,
              "selection":"Road ways clipped to source extent; named node context; tagged entrance/amenity/shop/address nodes, not validated as building identity. No relations.",
              "outputs":[save("osm-context.geojson",features),save("osm-tagged-points.geojson",points)]}
    (out/"context-manifest.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path,required=True)
    ap.add_argument("--manifest",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args();derive(a.source,a.manifest,a.out)