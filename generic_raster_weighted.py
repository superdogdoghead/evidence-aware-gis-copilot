"""Conservative source/target allocation with a native metric GeoTIFF weight surface.

The source totals are never replaced with the raster's own population/values.
Both methods use identical native geometry and the full source denominator.
"""
import base64
import hashlib
import math
from collections import defaultdict

from pyproj import CRS
from shapely import force_2d
from shapely.geometry import shape, box, mapping
from shapely.strtree import STRtree
from shapely.errors import GEOSException
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
import numpy as np

from generic_point_review import _collection, _crs, _converter, _json, _sha, WGS84
from generic_area_allocation import allocate_area, _area_tolerance, _sum
from generic_ancillary_area import _parse, _text, _product, export_comparison
from generic_raster_zonal import (_raw_raster, _open, _metadata, _valid_arrays,
                                  _window, MAX_CANDIDATES, MAX_INTERSECTIONS,
                                  MAX_ZONES, ZONE_BYTES)
SCHEMA="raster-weighted-area-comparison/1"
CONFIG={"source_crs","target_crs","raster_crs","field","semantics","value_unit",
        "band","weight_mode","weight_unit","metadata_reference","confirmed"}
MODES={"density","pixel_total"}

def compare_raster(source_raw,target_raw,raster_base64,config):
    if not isinstance(config,dict) or set(config)!=CONFIG or config["confirmed"] is not True:
        raise ValueError("Confirm additive source totals and native raster weight metadata")
    if config["weight_mode"] not in MODES:
        raise ValueError("Choose nonnegative pixel density or pixel-total weights")
    for k in ("value_unit","weight_unit"):
        _text(config[k],k,80)
    _text(config["metadata_reference"],"raster weight metadata",500)
    for k in ("source_crs","target_crs","raster_crs"):
        _text(config[k],k,5000)
    docs={k:_collection(_parse(raw,k,ZONE_BYTES),k) for k,raw in (("source",source_raw),("target",target_raw))}
    if any(not 1<=len(d["features"])<=MAX_ZONES for d in docs.values()):
        raise ValueError("Choose 1–500 polygons per layer")
    raw=_raw_raster(raster_base64)
    with _open(raw) as ds:
        meta=_metadata(ds)
        rcrs=CRS.from_user_input(ds.crs)
        if not rcrs.equals(CRS.from_user_input(config["raster_crs"]),ignore_axis_order=True):
            raise ValueError("Confirmed raster CRS conflicts with embedded GeoTIFF CRS")
        for role in docs:
            crs,_=_crs(docs[role],config[role+"_crs"])
            if not rcrs.equals(crs,ignore_axis_order=True):
                raise ValueError("Both polygon layers must already use the native projected metre raster CRS; reproject explicitly first")
        band=config["band"]
        if type(band) is not int or not 1<=band<=ds.count or not meta["bands"][band-1]["supported"]:
            raise ValueError("Choose a supported real numeric unscaled raster band")
        base=allocate_area(docs["source"],docs["target"],config["source_crs"],
                   config["target_crs"],config["field"],config["semantics"],_native_area_crs=rcrs)
        data,mask,nodata,finite,valid=_valid_arrays(ds,band)
        pixel_area=meta["pixel_area_m2"];a,_,c,_,e,f=meta["transform"]
        sg=[force_2d(shape(r["source_geometry"])) for r in base["sources"]]
        tg=[force_2d(shape(r["source_geometry"])) for r in base["targets"]]
        ttree=STRtree(tg)
        base_edges={(r["source_key"],r["target_key"]):r for r in base["edges"]}
        base_by_source=defaultdict(list)
        for edge in base["edges"]:base_by_source[edge["source_key"]].append(edge)
        by_s=defaultdict(list);by_t=defaultdict(list)
        fragments=[];triple=[];edges=[];sources=[];targets=[];candidate_count=0;pixels=set()
        try:
            for i,g in enumerate(sg):
                sr=base["sources"][i];key=sr["source_key"];total=sr["value"]
                r0,r1,c0,c1=_window(g.bounds,meta);candidate_count+=(r1-r0)*(c1-c0)
                if candidate_count>MAX_CANDIDATES:
                    raise ValueError("Candidate pixel limit exceeded; crop raster or subset source polygons")
                pieces=[];by_edge=defaultdict(list)
                for r in range(r0,r1):
                    for j in range(c0,c1):
                        cell=box(c+j*a,f+(r+1)*e,c+(j+1)*a,f+r*e)
                        piece=g.intersection(cell);area=float(piece.area)
                        if area<=0:continue
                        if not valid[r,j]:
                            reason="NoData" if nodata[r,j] else "masked" if not mask[r,j] else "nonfinite"
                            raise ValueError(f"{key}: positive source area intersects {reason} pixel row {r}, column {j}; unknown is not zero")
                        value=data[r,j].item()
                        if value<0 or isinstance(value,int) and value>2**53-1:
                            raise ValueError(f"{key}: valid intersecting raster weight must be nonnegative and safely representable")
                        density=value if config["weight_mode"]=="density" else value/pixel_area
                        if value>0 and (density<=0 or not math.isfinite(density)):
                            raise ValueError("Weight density outside numeric range")
                        weighted=_product(area,density)
                        record={"source_key":key,"pixel_row":r,"pixel_column":j,"pixel_value":value,
                                "intersection_area_m2":area,"density":density,"weighted_area":weighted}
                        fragments.append(record);pieces.append(record);pixels.add((r,j))
                        if len(fragments)>MAX_INTERSECTIONS:raise ValueError("Source/pixel evidence limit exceeded")
                        for ti in sorted(map(int,ttree.query(piece,predicate="intersects"))):
                            target_key=base["targets"][ti]["target_key"]
                            intersect=float(piece.intersection(tg[ti]).area)
                            if intersect<=0:continue
                            if (key,target_key) not in base_edges:raise ValueError("Triple intersection without uniform edge")
                            value_w=_product(intersect,density)
                            rec={"source_key":key,"target_key":target_key,"pixel_row":r,"pixel_column":j,
                                 "pixel_value":value,"intersection_area_m2":intersect,"density":density,"weighted_area":value_w}
                            triple.append(rec);by_edge[target_key].append(rec)
                            if len(triple)>MAX_INTERSECTIONS:raise ValueError("Triple intersection evidence limit exceeded")
                covered=_sum((x["intersection_area_m2"] for x in pieces),"valid source pixel area")
                tol=_area_tolerance(sr["area_m2"]);unknown=sr["area_m2"]-covered
                if not pieces or unknown>tol:raise ValueError(f"{key}: {unknown:.9g} m2 outside valid raster coverage; unknown is not zero")
                if -unknown>tol:raise ValueError("Raster coverage exceeds source area")
                denominator=_sum((x["weighted_area"] for x in pieces),"full-source raster weight")
                if total>0 and denominator<=0:raise ValueError(f"Zero raster weight for positive source total: {key}")
                for b in base_by_source[key]:
                    target_key=b["target_key"];group=by_edge[target_key]
                    support=_sum((x["weighted_area"] for x in group),"target raster weight")
                    frac=support/denominator if denominator>0 else None
                    estimate=total*frac if frac is not None else 0.0
                    if not math.isfinite(estimate):raise ValueError("Non-finite raster allocation")
                    edge={**b,"weighted_area":support,"source_denominator":denominator,
                          "ancillary_fraction":frac,"uniform_estimate":b["allocation"],
                          "ancillary_estimate":estimate,"difference":estimate-b["allocation"],"contribution_count":len(group)}
                    edges.append(edge);by_s[key].append(edge);by_t[target_key].append(edge)
                used=_sum((x["weighted_area"] for x in by_s[key]),"allocated raster weight")
                if used-denominator>max(denominator*1e-12,16*math.ulp(denominator)):raise ValueError("Target weighted support exceeds denominator")
                estimated=_sum((x["ancillary_estimate"] for x in by_s[key]),"source weighted estimate")
                sources.append({**sr,"classified_area_m2":covered,"classified_fraction":covered/sr["area_m2"],
                    "outside_ancillary_area_m2":max(0.,unknown),"full_source_weighted_area":denominator,"target_weighted_area":used,
                    "weighted_support_fraction":used/denominator if denominator>0 else None,
                    "uniform_estimate":sr["allocated"],"uniform_residual":sr["residual"],
                    "ancillary_estimate":estimated,"ancillary_residual":total-estimated,"difference":estimated-sr["allocated"]})
        except GEOSException as exc:raise ValueError("Native raster overlay failed; check polygon topology") from exc
    for target in base["targets"]:
        group=by_t[target["target_key"]]
        estimated=_sum((e["ancillary_estimate"] for e in group),"target estimate")
        targets.append({**target,"uniform_estimate":target["allocated"] if group else None,
                       "ancillary_estimate":estimated if group else None,"difference":estimated-target["allocated"] if group else None,
                       "weighted_area":_sum((e["weighted_area"] for e in group),"target weight"),
                       "comparison_status":"outside_source_support" if not group else
                       "partial_source_support" if target["area_m2"]-target["intersection_area_m2"]>target["area_tolerance_m2"] else "full_source_support"})
    allocated=_sum((e["ancillary_estimate"] for e in edges),"weighted allocated total")
    residual=_sum((s["ancillary_residual"] for s in sources),"weighted residual total")
    error=_sum((base["totals"]["source_total"],-allocated,-residual),"weighted conservation error")
    target_sum=_sum((r["ancillary_estimate"] for r in targets if r["ancillary_estimate"] is not None),"weighted target total")
    if abs(error)>base["totals"]["tolerance"] or abs(target_sum-allocated)>base["totals"]["tolerance"]:
        raise ValueError("Weighted conservation invariant failed")
    # Draw raster support envelope restricted to touched pixels, not a resampled raster.
    rr=[r for r,j in pixels];jj=[j for r,j in pixels]
    extent=box(c+min(jj)*a,f+(max(rr)+1)*e,c+(max(jj)+1)*a,f+min(rr)*e)
    outline=[{"geometry":mapping(_converter(rcrs,WGS84)(extent))}]
    raster_hash=hashlib.sha256(raw).hexdigest()
    result={"schema":SCHEMA,"config":config,
        "metadata":{"source_raw_sha256":hashlib.sha256(source_raw.encode("utf8")).hexdigest(),
                    "target_raw_sha256":hashlib.sha256(target_raw.encode("utf8")).hexdigest(),
                    "raster_raw_sha256":raster_hash,"ancillary_raw_sha256":raster_hash,
                    "source_canonical_sha256":_sha(docs["source"]),"target_canonical_sha256":_sha(docs["target"]),
                    "ancillary_canonical_sha256":_sha(meta),"baseline_sha256":base["sha256"],
                    "area_crs":rcrs.to_string(),"source_crs":base["metadata"]["source_crs"],"target_crs":base["metadata"]["target_crs"],
                    "raster_metadata":meta,"raster_crs":rcrs.to_string(),"display_crs":"EPSG:4326",
                    "method":"native_pixel_weighted_triple_intersection_over_full_source_weight",
                    "value_unit":config["value_unit"],"relative_density_unit":config["weight_unit"] if config["weight_mode"]=="density" else config["weight_unit"]+"/m2",
                    "metadata_reference":config["metadata_reference"],
                    "nodata_policy":"complete valid coverage required; any positive source/invalid pixel overlap blocks"},
        "totals":{"source_total":base["totals"]["source_total"],"uniform_allocated":base["totals"]["allocated_total"],
                  "uniform_residual":base["totals"]["residual_total"],"ancillary_allocated":allocated,
                  "ancillary_residual":residual,"difference":allocated-base["totals"]["allocated_total"],
                  "uniform_conservation_error":base["totals"]["conservation_error"],"ancillary_conservation_error":error,
                  "tolerance":base["totals"]["tolerance"],"source_area_m2":base["totals"]["source_area_m2"],
                  "classified_area_m2":_sum((s["classified_area_m2"] for s in sources),"valid area"),
                  "unclassified_area_m2":_sum((s["outside_ancillary_area_m2"] for s in sources),"unclassified area"),
                  "source_count":len(sources),"target_count":len(targets),"ancillary_count":len(pixels),
                  "edge_count":len(edges),"contribution_count":len(triple)},
        "sources":sources,"targets":targets,"ancillary":outline,"edges":edges,
        "source_pixel_fragments":fragments,"triple_intersections":triple,
        "outside_source_target_overlaps":base["outside_source_target_overlaps"],
        "limitations":["Native projected planar areas for both models; not necessarily equal-area or geodesic. All layers must already share raster CRS. No implicit reprojection/resampling.",
          "Density uses pixel value times overlap area; pixel-total uses value times overlap fraction under uniform support within each pixel. Values are relative weighting assumptions, not estimated target observations.",
          "Every source requires complete valid raster coverage; missing outside/masked/NoData is not zero. Numerically tiny coverage gaps within area tolerance are the only tolerated discrepancy.",
          "Whole-source denominator includes pixels outside targets; residual is retained. Outside source target estimate is null; covered zero weight is zero.",
          "A less complex baseline may be better. Same-sample observation validation is distinct from weight calibration. The display outline is the touched-pixel bounding envelope, not a raster value map."]+base["warnings"]}
    result["sha256"]=_sha(result)
    check_reopen_size({"source_raw":source_raw,"target_raw":target_raw,"raster_base64":raster_base64,"config":config},result)
    return result

def check_reopen_size(payload,result):
    evidence=_json(result)
    if len(evidence.encode("utf8"))>20*1024*1024 or len(_json({"payload":payload,"evidence":evidence}).encode("utf8"))>30*1024*1024:
        raise ValueError("Evidence or complete reopen request would exceed size limit; subset the inputs")

def reopen_raster(payload,evidence):
    old=_parse(evidence,"saved raster-weighted evidence",20*1024*1024)
    if not isinstance(old,dict) or old.get("schema")!=SCHEMA or old.get("sha256")!=_sha({k:v for k,v in old.items() if k!="sha256"}):
        raise ValueError("Raster-weighted evidence SHA256 mismatch")
    current=compare_raster(**payload)
    if current["sha256"]!=old["sha256"]:raise ValueError("Saved evidence does not match recomputed raster, source, target or settings")
    return export_comparison(current)

def demo():
    x,y=4321000,3210200
    with MemoryFile() as mem:
        with mem.open(driver="GTiff",width=3,height=1,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(x,y,100,100)) as ds:
            ds.write(np.array([[1,3,4]],dtype="float32"),1)
        raw=mem.read()
    def doc(rows):
        return _json({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3035"}},
                      "features":[{"type":"Feature","id":k,"geometry":mapping(g),"properties":p} for k,g,p in rows]})
    return {"source_raw":doc([("S",box(x,y-100,x+300,y),{"people":120})]),
            "target_raw":doc([("T1",box(x,y-100,x+100,y),{}),("T2",box(x+100,y-100,x+200,y),{}),
                              ("OUT",box(x+350,y-100,x+400,y),{})]),
            "raster_base64":base64.b64encode(raw).decode("ascii"),
            "config":{"source_crs":"EPSG:3035","target_crs":"EPSG:3035","raster_crs":"EPSG:3035","field":"people","semantics":"additive_total","value_unit":"people",
                      "band":1,"weight_mode":"density","weight_unit":"relative density","metadata_reference":"Synthetic 100 m projected pixels; stipulated density 1,3,4; no observed population.","confirmed":True}}
