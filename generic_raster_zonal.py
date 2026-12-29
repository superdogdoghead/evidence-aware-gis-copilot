"""Offline GeoTIFF / polygon zonal statistics with explicit pixel semantics.

Both estimators use the same unresampled band and validity mask. Exact fractional
intersection uses planar native CRS areas; centre inclusion is a separate
discrete estimator and is not an accuracy reference.
"""
from collections import defaultdict
from contextlib import contextmanager
import base64
import binascii
import csv
import hashlib
import io
import json
import math

import numpy as np
from pyproj import CRS
from rasterio import Env
from rasterio.io import MemoryFile
from rasterio.errors import RasterioError
from rasterio.transform import from_origin
from shapely.geometry import box, Point, mapping
from shapely.errors import GEOSException
from generic_point_review import (_collection, _crs, _features, _converter, _number,
                                  _bounds_finite, _json, _sha, _csv_safe)
from generic_grid_support import _unique_pairs

SCHEMA="raster-zonal-comparison/1"
RASTER_BYTES=12*1024*1024
ZONE_BYTES=4*1024*1024
MAX_PIXELS=4_000_000
MAX_ZONES=500
MAX_CANDIDATES=180_000
MAX_INTERSECTIONS=30_000
MAX_CLASSES=1000
CONFIG={"band","raster_crs","zone_crs","semantics","unit","metadata_reference","confirmed"}
SEMANTICS={"intensity","categorical","pixel_total"}

def _raw_raster(encoded):
    if not isinstance(encoded,str) or not 1<=len(encoded)<=4*((RASTER_BYTES+2)//3):
        raise ValueError("Provide raw base64 GeoTIFF bytes up to 12 MiB")
    try: raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:raise ValueError("Invalid raster base64") from exc
    if not 0<len(raw)<=RASTER_BYTES or raw[:4] not in (b"II*\x00",b"MM\x00*",b"II+\x00",b"MM\x00+"):
        raise ValueError("Only original TIFF/BigTIFF file bytes (not VRT/URL) are admitted")
    return raw

def _parse(raw,label,limit):
    if not isinstance(raw,str) or not 0<len(raw.encode("utf8"))<=limit:
        raise ValueError(f"{label}: expected original UTF-8 JSON within the size limit")
    try:return json.loads(raw,object_pairs_hook=_unique_pairs)
    except (ValueError,RecursionError) as exc:raise ValueError(f"{label}: invalid or ambiguous JSON") from exc

def _label(value,label,maximum=500):
    if not isinstance(value,str) or not 1<=len(value.strip())<=maximum:raise ValueError(f"Provide explicit {label}")
    return value

def _serial_number(x):
    if x is None:return None
    if isinstance(x,np.generic):x=x.item()
    return x if math.isfinite(x) else str(x)

def _metadata(ds):
    if ds.driver!="GTiff" or not ds.crs:
        raise ValueError("GeoTIFF must have an embedded CRS")
    crs=CRS.from_user_input(ds.crs)
    if not crs.is_projected or len(crs.axis_info)!=2 or any(a.unit_conversion_factor!=1 for a in crs.axis_info):
        raise ValueError("Use a projected two-dimensional metre CRS; geographic degree and non-metre raster grids are unsupported")
    if ds.width<=0 or ds.height<=0 or ds.width*ds.height>MAX_PIXELS or not 1<=ds.count<=32:
        raise ValueError("Raster limit: positive dimensions, at most 4 million cells and 32 bands; crop first")
    a,b,c,d,e,f=tuple(ds.transform)[:6]
    if not all(math.isfinite(v) for v in (a,b,c,d,e,f)) or not a>0 or not e<0 or b!=0 or d!=0:
        raise ValueError("North-up unrotated affine raster required; no resampling or implicit reprojecting")
    if not all(math.isfinite(v) for v in ds.bounds) or not math.isfinite(a*(-e)) or a*(-e)<=0:
        raise ValueError("Invalid raster bounds or pixel area")
    if (c+a==c or f+e==f or c+ds.width*a==c or f+ds.height*e==f):
        raise ValueError("Raster cells collapse at floating-point precision")
    bands=[]
    for i in range(ds.count):
        dtype=np.dtype(ds.dtypes[i])
        supported=dtype.kind in "iuf" and dtype.itemsize<=8 and ds.scales[i]==1 and ds.offsets[i]==0 and ds.colorinterp[i].name!="alpha"
        bands.append({"band":i+1,"dtype":ds.dtypes[i],"nodata":_serial_number(ds.nodatavals[i]),
                      "mask_flags":[flag.name for flag in ds.mask_flag_enums[i]],"scale":_serial_number(ds.scales[i]),
                      "offset":_serial_number(ds.offsets[i]),"unit_metadata":ds.units[i],"supported":bool(supported),
                      "description":ds.descriptions[i]})
    return {"raster_crs":crs.to_string(),"width":ds.width,"height":ds.height,"band_count":ds.count,
            "transform":[a,b,c,d,e,f],"bounds":list(ds.bounds),"pixel_width_m":a,"pixel_height_m":-e,"pixel_area_m2":a*-e,
            "bands":bands}

@contextmanager
def _open(raw):
    # Only in-memory TIFF bytes; no URL, external sidecar, GDAL directory scan or online PROJ.
    try:
        with Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",PROJ_NETWORK="OFF",GDAL_PAM_ENABLED="NO"):
            with MemoryFile(raw) as memory:
                with memory.open(driver="GTiff",GEOREF_SOURCES="INTERNAL") as ds:
                    yield ds
    except RasterioError as exc:
        raise ValueError("GeoTIFF could not be decoded locally; check the original file") from exc

def preflight(raster_base64):
    raw=_raw_raster(raster_base64)
    with _open(raw) as ds:
        return {**_metadata(ds),"raw_sha256":hashlib.sha256(raw).hexdigest()}

def _polygon_rows(zone_raw,explicit):
    doc=_collection(_parse(zone_raw,"Zones",ZONE_BYTES),"Zones")
    if not 1<=len(doc["features"])<=MAX_ZONES:
        raise ValueError(f"Choose between 1 and {MAX_ZONES} zones")
    _label(explicit,"polygon CRS",5000)
    crs,origin=_crs(doc,explicit)
    rows,native,_=_features(doc,"polygon",crs)
    for row in rows:
        if row["status"]!="valid" or row["duplicate_id"]:
            raise ValueError(f"Invalid polygon or duplicate zone ID: {row['polygon_key']} ({row['invalid_reason'] or 'duplicate_id'})")
    return doc,crs,origin,rows,native

def _sum(vals,label):
    try:v=math.fsum(vals)
    except (OverflowError,ValueError) as exc:raise ValueError(f"Nonfinite {label}; rescale input values") from exc
    if not math.isfinite(v):raise ValueError(f"Nonfinite {label}; rescale input values")
    return v

def _class_value(value):
    # Categories are exact integer codes, not measured magnitudes.
    if not float(value).is_integer() or abs(value)>2**53-1:
        raise ValueError("Categorical semantics require exact integer class codes in the safe numeric range")
    return int(value)

def _valid_arrays(ds,band):
    data=ds.read(band,masked=False)
    m=ds.read_masks(band)!=0
    nodata=ds.nodatavals[band-1]
    nodata_match=np.zeros(data.shape,dtype=bool)
    if nodata is not None:
        nodata_match=np.isnan(data) if math.isnan(nodata) else data==nodata
    finite=np.isfinite(data)
    valid=m & ~nodata_match & finite
    return data,m,nodata_match,finite,valid

def _window(bounds,meta,pad=0):
    a,_,c,_,e,f=meta["transform"]; w,h=meta["width"],meta["height"]
    xmin,ymin,xmax,ymax=bounds
    return (max(0,min(h,math.floor((f-ymax)/(-e))-pad)),
            max(0,min(h,math.ceil((f-ymin)/(-e))+pad)),
            max(0,min(w,math.floor((xmin-c)/a)-pad)),
            max(0,min(w,math.ceil((xmax-c)/a)+pad)))

def _stats(records,semantics):
    area_records=[r for r in records if r["status"]=="valid"]
    centre_records=[r for r in area_records if r["center_in_zone"]]
    area_valid=_sum((r["intersection_area_m2"] for r in area_records),"valid area")
    result={"valid_intersecting_pixels":len(area_records),"center_valid_pixels":len(centre_records)}
    if semantics=="intensity":
        area_value=_sum((r["value"]*(r["intersection_area_m2"]/area_valid) for r in area_records),"weighted mean") if area_valid else None
        center_value=_sum((r["value"]/len(centre_records) for r in centre_records),"center mean") if centre_records else None
    elif semantics=="pixel_total":
        area_value=_sum((r["value"]*r["pixel_fraction"] for r in area_records),"fractional pixel total") if area_records else None
        center_value=_sum((r["value"] for r in centre_records),"center pixel total") if centre_records else None
    else:
        area_by_class=defaultdict(list);center_by_class=defaultdict(int)
        for r in area_records:area_by_class[r["value"]].append(r["intersection_area_m2"])
        for r in centre_records:center_by_class[r["value"]]+=1
        if len(area_by_class)>MAX_CLASSES:raise ValueError("Too many distinct classes; select a categorical band with fewer codes")
        classes=[{"class_code":k,"valid_area_m2":_sum(area_by_class[k],"class area"),"center_count":center_by_class[k]} for k in sorted(area_by_class)]
        for row in classes:
            row["area_share_valid"]=row["valid_area_m2"]/area_valid
            row["center_share_valid"]=row["center_count"]/len(centre_records) if centre_records else None
        area_value=center_value=None
        result["classes"]=classes
    result.update(area_statistic=area_value,center_statistic=center_value,
                  difference=_sum((area_value,-center_value),"method difference") if area_value is not None and center_value is not None else None)
    return result

def _preview(data,valid,window,meta):
    r0,r1,c0,c1=window
    if r0>=r1 or c0>=c1:r0,r1,c0,c1=0,meta["height"],0,meta["width"]
    nh,nw=min(40,r1-r0),min(40,c1-c0)
    rr=np.minimum(r1-1,r0+((np.arange(nh)+.5)*(r1-r0)/nh).astype(int))
    cc=np.minimum(c1-1,c0+((np.arange(nw)+.5)*(c1-c0)/nw).astype(int))
    a,_,c,_,e,f=meta["transform"]
    grid=[[_serial_number(data[i,j]) if valid[i,j] else None for j in cc] for i in rr]
    return {"bounds":[c+c0*a,f+r1*e,c+c1*a,f+r0*e],"row_range":[r0,r1],"column_range":[c0,c1],
            "values":grid,"sampling":"nearest_display_only"}

def analyze_zones(raster_base64,zone_raw,config):
    if not isinstance(config,dict) or set(config)!=CONFIG or config["confirmed"] is not True:
        raise ValueError("Explicit band, coordinate systems, pixel semantics, units and metadata confirmation required")
    if config["semantics"] not in SEMANTICS:raise ValueError("Choose intensity, integer categorical, or nonnegative pixel-total semantics")
    _label(config["unit"],"data unit or class-code legend label",80)
    _label(config["metadata_reference"],"data and pixel semantics metadata citation")
    _label(config["raster_crs"],"raster CRS",5000)
    raw=_raw_raster(raster_base64)
    doc,zcrs,zorigin,rows,native=_polygon_rows(zone_raw,config["zone_crs"])
    with _open(raw) as ds:
        meta=_metadata(ds)
        rcrs=CRS.from_user_input(ds.crs)
        if not rcrs.equals(CRS.from_user_input(config["raster_crs"]),ignore_axis_order=True):
            raise ValueError("Confirmed raster CRS conflicts with embedded GeoTIFF CRS")
        band=config["band"]
        if type(band) is not int or not 1<=band<=ds.count or not meta["bands"][band-1]["supported"]:
            raise ValueError("Select a real numeric band, scale=1 offset=0, non-alpha; transformed/complex bands unsupported")
        data,mask,nodata,finite,valid=_valid_arrays(ds,band)
        transform=_converter(zcrs,rcrs)
        a,_,c,_,e,f=meta["transform"];pixel_area=meta["pixel_area_m2"]
        all_cells=[];out=[];candidate_count=0
        try:
            for zone in rows:
                key=zone["polygon_key"];geom=transform(native[key])
                if not _bounds_finite(geom) or not geom.is_valid or geom.area<=0 or not math.isfinite(geom.area):
                    raise ValueError(f"Invalid zone after projection: {key}")
                area=float(geom.area);r0,r1,c0,c1=_window(geom.bounds,meta)
                candidate_count+=(r1-r0)*(c1-c0)
                if candidate_count>MAX_CANDIDATES:raise ValueError("Candidate pixel limit exceeded; crop raster or subset zones first")
                records=[]
                for i in range(r0,r1):
                    for j in range(c0,c1):
                        cell=box(c+j*a,f+(i+1)*e,c+(j+1)*a,f+i*e)
                        overlap=float(geom.intersection(cell).area)
                        if overlap<=0:continue
                        if overlap-pixel_area>max(pixel_area*1e-10,32*math.ulp(pixel_area)):
                            raise ValueError("Pixel overlap exceeds projected cell area; invalid numeric geometry")
                        fraction=overlap/pixel_area
                        if valid[i,j]:
                            v=data[i,j].item()
                            if isinstance(v,int) and abs(v)>2**53-1:raise ValueError("Integer pixel exceeds exact double range")
                            if config["semantics"]=="categorical":v=_class_value(v)
                            if config["semantics"]=="pixel_total" and v<0:raise ValueError("Pixel-total semantics require nonnegative valid values")
                            status="valid"
                        else:
                            v=None
                            status="nodata" if nodata[i,j] else "mask_invalid" if not mask[i,j] else "nonfinite"
                        record={"zone_key":key,"row":i,"column":j,"intersection_area_m2":overlap,
                                "pixel_fraction":fraction,"center_in_zone":bool(geom.covers(Point(c+(j+.5)*a,f+(i+.5)*e))),
                                "status":status,"value":v}
                        records.append(record);all_cells.append(record)
                        if len(all_cells)>MAX_INTERSECTIONS:raise ValueError("Intersection evidence limit exceeded; subset to a smaller local study area")
                covered=_sum((r["intersection_area_m2"] for r in records),"raster coverage")
                valid_area=_sum((r["intersection_area_m2"] for r in records if r["status"]=="valid"),"valid coverage")
                tol=max(area*1e-10,32*math.ulp(area))
                if covered-area>tol or valid_area-covered>tol:raise ValueError("Zone coverage exceeds geometry area")
                outside=max(0.0,area-covered);invalid=max(0.0,covered-valid_area)
                status="no_raster_overlap" if covered==0 else "no_valid_data" if valid_area==0 else "partial_valid_coverage" if area-valid_area>tol else "full_valid_coverage"
                out.append({**zone,"zone_key":key,"projected_geometry":mapping(geom),"zone_area_m2":area,
                            "raster_overlap_m2":covered,"valid_area_m2":valid_area,"invalid_area_m2":invalid,
                            "outside_raster_m2":outside,"raster_coverage_fraction":covered/area,
                            "preview":_preview(data,valid,_window(geom.bounds,meta,pad=1),meta) if covered>0 else None,
                            "valid_coverage_fraction":valid_area/area,"coverage_status":status,
                            "intersecting_pixels":len(records),"center_selected_pixels":sum(r["center_in_zone"] for r in records),
                            "invalid_reason_area_m2":{k:_sum((r["intersection_area_m2"] for r in records if r["status"]==k),k+" area") for k in ("nodata","mask_invalid","nonfinite")},
                            **_stats(records,config["semantics"])})
        except GEOSException as exc:raise ValueError("Zone overlay failed; repair/reproject explicitly outside this workflow") from exc
    result={"schema":SCHEMA,"config":config,
            "metadata":{**meta,"zone_crs":zcrs.to_string(),"zone_crs_origin":zorigin,
                        "raster_raw_sha256":hashlib.sha256(raw).hexdigest(),
                        "zone_raw_sha256":hashlib.sha256(zone_raw.encode("utf8")).hexdigest(),
                        "zone_canonical_sha256":_sha(doc),
                        "method":"native_planar_exact_pixel_fraction_and_center_covers",
                        "nodata_policy":"GDAL band mask AND not declared NoData AND finite; reason priority declared NoData, mask, nonfinite"},
            "counts":{"zones":len(out),"intersections":len(all_cells),"candidate_cells":candidate_count,
                      "full":sum(z["coverage_status"]=="full_valid_coverage" for z in out),
                      "partial":sum(z["coverage_status"]=="partial_valid_coverage" for z in out),
                      "no_valid":sum(z["coverage_status"]=="no_valid_data" for z in out),
                      "outside":sum(z["coverage_status"]=="no_raster_overlap" for z in out)},
            "zones":out,"cell_evidence":all_cells,
            "limitations":["Native projected planar areas, not geodesic; polygon reprojection transforms vertices only. No raster resampling, automatic geometry repair, geographic-degree, rotated/skewed grid, nonunit scale/offset or alpha bands.",
                           "Pixel semantics are user-confirmed. Intensity = valid-area weighted mean, category = class shares (valid area or center count), pixel total = nonnegative pixel value times overlap fraction assuming uniformity within that pixel. Units are not inferred.",
                           "Missing, masked, nonfinite and outside-raster coverage is never assigned zero. Incomplete zone statistics cover only valid support. No valid data gives null, not zero.",
                           "Centre comparison uses whole valid selected pixels; center on polygon boundary is included. Each zone is independent; overlapping zones/boundary centers may duplicate if summed. No whole-raster conservation or accuracy claim.",
                           "Display uses nearest samples only for visualization; all statistics and evidence use original pixels. Difference is method sensitivity, not calibrated uncertainty."]}
    result["sha256"]=_sha(result)
    return result

def _sealed(result):
    if result.get("schema")!=SCHEMA or result.get("sha256")!=_sha({k:v for k,v in result.items() if k!="sha256"}):
        raise ValueError("Raster comparison evidence SHA256 mismatch; rebuild")

def export_zones(result):
    _sealed(result)
    fields=["audit_sha256","row_type","zone_key","original_id","coverage_status","zone_area_m2","raster_overlap_m2","valid_area_m2","outside_raster_m2","invalid_area_m2","valid_coverage_fraction","area_statistic","center_statistic","difference","class_code","class_area_m2","class_area_share","class_center_count","class_center_share","pixel_row","pixel_column","cell_status","value","intersection_area_m2","pixel_fraction","center_in_zone"]
    output=io.StringIO(newline="");writer=csv.DictWriter(output,fieldnames=fields);writer.writeheader()
    for z in result["zones"]:
        key=z["zone_key"]
        row={k:z.get(k) for k in fields}
        row.update(audit_sha256=result["sha256"],row_type="zone",original_id=z["source_id"])
        writer.writerow({k:_csv_safe(v) for k,v in row.items()})
        for cls in z.get("classes",[]):
            writer.writerow(dict(audit_sha256=result["sha256"],row_type="class",zone_key=key,class_code=cls["class_code"],class_area_m2=cls["valid_area_m2"],class_area_share=cls["area_share_valid"],class_center_count=cls["center_count"],class_center_share=cls["center_share_valid"]))
    for cell in result["cell_evidence"]:
        writer.writerow(dict(audit_sha256=result["sha256"],row_type="pixel",zone_key=cell["zone_key"],pixel_row=cell["row"],pixel_column=cell["column"],cell_status=cell["status"],value=cell["value"],intersection_area_m2=cell["intersection_area_m2"],pixel_fraction=cell["pixel_fraction"],center_in_zone=cell["center_in_zone"]))
    # RFC 7946 geometry from original zones converted to WGS84 by the existing validator.
    features=[]
    for z in result["zones"]:
        properties={k:z[k] for k in ("zone_key","coverage_status","zone_area_m2","raster_overlap_m2","valid_area_m2","invalid_area_m2","outside_raster_m2","valid_coverage_fraction","area_statistic","center_statistic","difference")}
        properties.update(original_id=_json(z["source_id"]) if z["source_id"] is not None else None,
                          semantics=result["config"]["semantics"],unit=result["config"]["unit"],
                          audit_sha256=result["sha256"],class_statistics_json=_json(z["classes"]) if "classes" in z else None)
        features.append({"type":"Feature","id":z["zone_key"],"geometry":z["geometry"],"properties":properties})
    return {"result":result,"evidence_json":_json(result),"csv":output.getvalue(),"zone_geojson":_json({"type":"FeatureCollection","features":features})}

def reopen_zones(payload,evidence):
    old=_parse(evidence,"Saved evidence",32*1024*1024);_sealed(old)
    current=analyze_zones(**payload)
    if current["sha256"]!=old["sha256"]:raise ValueError("Saved comparison does not match recomputed raster, zones and configuration")
    return export_zones(current)

def demo():
    x,y=4321000,3210200
    data=np.array([[10,20,30],[40,-9999,60]],dtype="float32")
    with Env(GDAL_PAM_ENABLED="NO"):
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",width=3,height=2,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(x,y,100,100),nodata=-9999) as ds:ds.write(data,1)
            raw=mem.read()
    shapes=[("mixed",box(x+20,y-150,x+180,y-20)),("only-nodata",box(x+100,y-200,x+200,y-100)),("outside",box(x+330,y-150,x+400,y-50))]
    zones={"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3035"}},"features":[{"type":"Feature","id":k,"geometry":mapping(g),"properties":{}} for k,g in shapes]}
    cfg={"band":1,"raster_crs":"EPSG:3035","zone_crs":"EPSG:3035","semantics":"intensity","unit":"synthetic unit","metadata_reference":"Synthetic 100 m pixels; 10/20/30, 40/NoData/60; values constant within each cell; synthetic zones.","confirmed":True}
    return {"raster_base64":base64.b64encode(raw).decode("ascii"),"zone_raw":_json(zones),"config":cfg}
