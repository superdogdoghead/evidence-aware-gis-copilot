"""Public count-based auxiliary grid; a hypothetical relative-density scenario.

Uses NYC OTI Building Footprints query counts for six adjacent rectangles spanning
the complete seven-tract source extent, plus an outer margin. Counts represent
intersecting footprint records, so a footprint across a cell boundary may be
counted in both. The explicit 1+count index is a demonstration assumption, not a
population density measurement or calibrated weight; it doesn't use POP100.
Current footprint inventory does not establish 2020 vintage.
"""
import argparse,json,hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from shapely.geometry import shape,box,mapping

URL="https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services/BUILDING_view/FeatureServer/0/query"

def acquire(source,out):
    out.mkdir(parents=True,exist_ok=True)
    doc=json.loads(source.read_text(encoding="utf-8"));b=[shape(f["geometry"]).bounds for f in doc["features"]]
    # Adjacent full-extent rectangles, same shared vertex coordinates.
    lo,la,hi,ha=min(x[0] for x in b)-.001,min(x[1] for x in b)-.001,max(x[2] for x in b)+.001,max(x[3] for x in b)+.001
    xs=[lo+(hi-lo)*i/3 for i in range(4)];ys=[la+(ha-la)*j/2 for j in range(3)]
    def query(ij):
        i,j=ij;bounds=(xs[i],ys[j],xs[i+1],ys[j+1])
        q=dict(where="1=1",geometry=",".join(map(str,bounds)),geometryType="esriGeometryEnvelope",inSR=4326,
               spatialRel="esriSpatialRelIntersects",returnCountOnly="true",f="json")
        url=URL+"?"+urlencode(q)
        req=Request(url,headers={"User-Agent":"EvidenceAwareGIS/paired-public-benchmark"})
        with urlopen(req,timeout=35) as res:raw=res.read(100_000)
        data=json.loads(raw);count=data.get("count")
        if type(count) is not int or count<0 or data.get("error"):raise ValueError("Invalid public footprint count")
        return {"cell":f"C{i+1}-{j+1}","count":count,"bounds":bounds,"url":url,"response_sha256":hashlib.sha256(raw).hexdigest()}
    with ThreadPoolExecutor(max_workers=3) as pool:records=list(pool.map(query,[(i,j) for j in range(2) for i in range(3)]))
    aux={"type":"FeatureCollection","features":[{"type":"Feature","id":r["cell"],"geometry":mapping(box(*r["bounds"])),"properties":{"building_record_intersections":r["count"],"relative_density_index":r["count"]+1}} for r in records]}
    (out/"aux-count-grid.geojson").write_text(json.dumps(aux),encoding="utf-8")
    (out/"aux-count-manifest.json").write_text(json.dumps({"provider":URL,"retrieved_utc":datetime.now(timezone.utc).isoformat(),"records":records,"assumption":"Equal-degree cells; 1 + footprint record intersection count as a stipulated relative index (no POP100 fitting); crossing records may repeat, not a count of persons or independent density observation; current inventory vintage differs from 2020.","coverage":"Rectangles cover whole source extent; complete geometric classification, not complete historic footprint inventory"},indent=2),encoding="utf-8")
    print([r["count"] for r in records])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("out",type=Path);a=p.parse_args();acquire(a.source,a.out)
