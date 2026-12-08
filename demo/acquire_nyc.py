"""Download bounded official NYC extracts and prepare analysis GeoPackages."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import urllib.parse
import urllib.request

from shapely import box, make_valid
from shapely.geometry import shape, mapping, MultiPolygon

BUILDINGS = "https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services/BUILDING_view/FeatureServer/0"
FLOOD = "https://data.cityofnewyork.us/resource/27ya-gqtm.geojson"
VIEWS = "https://data.cityofnewyork.us/api/views/"
AREA = (-74.019, 40.671, -74.0025, 40.686)
FLOOD_AREA = (-74.024, 40.666, -73.9975, 40.691)
FIELDS = ("OBJECTID","DOITT_ID","BIN","FEATURE_CODE","GEOM_SOURCE","GROUND_ELEVATION",
          "HEIGHT_ROOF","CONSTRUCTION_YEAR")


def fetch(base, params, target):
    url = base + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url,timeout=45) as response:
        raw = response.read(24*1024*1024+1)
    if len(raw) > 24*1024*1024:
        raise ValueError("Source response exceeds the study-area budget")
    payload = json.loads(raw)
    if "error" in payload:
        raise ValueError(payload["error"])
    target.write_bytes(raw)
    return payload, url


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def polygons(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]
    return [part for item in getattr(geometry,"geoms",[]) for part in polygons(item)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--existing-gdal-tools",type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if (out/"dataset-manifest.json").exists():
        raise SystemExit("Choose an empty output or a new acquisition directory.")
    raw = out/"sources"
    raw.mkdir(exist_ok=True)
    requests = {}
    def get(base,params,name):
        source=raw/name
        payload,url=fetch(base,params,source)
        requests[name]={"url":url,"sha256":sha(source)}
        return payload

    building_metadata = get(BUILDINGS,{"f":"json"},"oti-building-layer.json")
    catalog = {id:get(VIEWS+id,{},"catalog-"+id+".json") for id in ["5zhs-2jue","27ya-gqtm"]}
    spatial = {"where":"1=1","geometry":",".join(map(str,AREA)),"geometryType":"esriGeometryEnvelope",
               "inSR":"4326","spatialRel":"esriSpatialRelIntersects"}
    ids = sorted(get(BUILDINGS+"/query",spatial|{"f":"json","returnIdsOnly":"true"},"building-objectids.json")["objectIds"])
    assert 20 < len(ids) <= 15000
    buildings = []
    b_excluded = []
    study = box(*AREA)
    for start in range(0,len(ids),120):
        batch=ids[start:start+120]
        doc=get(BUILDINGS+"/query",{"f":"geojson","objectIds":",".join(map(str,batch)),"outFields":",".join(FIELDS),
                 "outSR":"4326","returnGeometry":"true"},f"buildings-{start:05d}.geojson")
        assert not doc.get("exceededTransferLimit")
        assert {f["properties"]["OBJECTID"] for f in doc["features"]} == set(batch)
        for feature in doc["features"]:
            p=feature["properties"]
            g=shape(feature["geometry"]) if feature["geometry"] else None
            if g is None or g.is_empty:
                b_excluded.append({"objectid":p["OBJECTID"],"reason":"empty geometry or no polygon"})
                continue
            if not g.is_valid:
                b_excluded.append({"objectid":p["OBJECTID"],"reason":"invalid geometry"})
                continue
            if not g.intersects(study):
                b_excluded.append({"objectid":p["OBJECTID"],"reason":"outside exact WGS84 study rectangle"})
                continue
            original=p.get("HEIGHT_ROOF")
            p["roof_height_valid_ft"] = original if isinstance(original,(int,float)) and original > 0 else None
            buildings.append(feature)

    w,s,e,n=FLOOD_AREA
    where=f"intersects(the_geom, 'POLYGON (({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))')"
    flood=get(FLOOD,{"$where":where,"$limit":1000,"$order":":id"},"floodplain-source.geojson")
    assert 0 < len(flood["features"]) < 1000
    flood_output=[]
    flood_exclusions=[]
    flood_repaired=[]
    for index,feature in enumerate(flood["features"],1):
        g=shape(feature["geometry"]) if feature["geometry"] else None
        if g is None or g.is_empty:
            flood_exclusions.append({"row":index,"reason":"no polygon geometry"})
            continue
        if not g.is_valid:
            flood_repaired.append(index)
            g=make_valid(g)
        parts=polygons(g.intersection(box(*FLOOD_AREA)))
        if not parts:
            flood_exclusions.append({"row":index,"reason":"clipped to a non-polygon"})
            continue
        feature["geometry"]=mapping(MultiPolygon(parts))
        flood_output.append(feature)

    def convert(source,target,table):
        if args.existing_gdal_tools:
            import ctypes
            import os
            import rasterio
            helpers=runpy.run_path(str(args.existing_gdal_tools.resolve()))
            directory=Path(rasterio.__file__).resolve().parents[1]/"rasterio.libs"
            with rasterio.Env(), os.add_dll_directory(str(directory)):
                gdal=helpers["GDAL"](ctypes.CDLL(str(next(directory.glob("gdal-*.dll")))))
                gdal.convert(source,target,"-nln",table,"-a_srs","EPSG:4326","-nlt","PROMOTE_TO_MULTI")
        else:
            tool=shutil.which("ogr2ogr")
            if not tool:
                raise RuntimeError("Install GDAL ogr2ogr or use --existing-gdal-tools with the verified local converter.")
            subprocess.run([tool,"-f","GPKG",str(target),str(source),"-nln",table,"-a_srs","EPSG:4326",
                            "-nlt","PROMOTE_TO_MULTI"],check=True)

    derived={}
    for layer,features in (("nyc_buildings",buildings),("nyc_floodplain_2050s",flood_output)):
        source=out/(layer+"-prepared.geojson")
        source.write_text(json.dumps({"type":"FeatureCollection","features":features},separators=(",",":"))+"\n",encoding="utf-8")
        target=out/(layer+".gpkg")
        convert(source,target,layer)
        derived[target.name]={"features":len(features),"sha256":sha(target),"crs":"EPSG:4326"}
    valid=[row["properties"]["roof_height_valid_ft"] for row in buildings]
    summary={"acquired_at":datetime.now(timezone.utc).isoformat(),"study_area_wgs84":AREA,"flood_clip_wgs84":FLOOD_AREA,
             "sources":requests,"version":{"oti_last_edit_ms":building_metadata.get("editingInfo",{}).get("lastEditDate"),
                 "building_catalog_updated_epoch":catalog["5zhs-2jue"].get("rowsUpdatedAt"),
                 "flood_catalog_updated_epoch":catalog["27ya-gqtm"].get("rowsUpdatedAt")},
             "derived":derived,"building_source_count":len(ids),"building_exclusions":b_excluded,
             "flood_source_count":len(flood["features"]),"flood_exclusions":flood_exclusions,"flood_repaired":flood_repaired,
             "roof_unavailable":valid.count(None),"roof_zero":sum(row["properties"].get("HEIGHT_ROOF") == 0 for row in buildings),
             "roof_null":sum(row["properties"].get("HEIGHT_ROOF") is None for row in buildings),
             "roof_negative":sum(isinstance(row["properties"].get("HEIGHT_ROOF"),(int,float)) and row["properties"]["HEIGHT_ROOF"]<0 for row in buildings)}
    (out/"dataset-manifest.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({key:summary[key] for key in ["derived","building_source_count","flood_source_count","roof_unavailable"]}))


if __name__=="__main__":
    main()
