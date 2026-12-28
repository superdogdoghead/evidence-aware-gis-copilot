"""Independent SQLite / GDAL / Shapely readback and scientific verification.

Run with a Python environment containing pyogrio (GDAL), shapely, pyproj.
Input collections are the actual public bounded NYC pilot, plus synthetic cases.
The backend writer creates bytes; geometry and math checks below do not import its
geometry routines or trust the result's candidate/edge arrays as the reference.
"""
import base64
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import struct
import sys
import warnings

import pyogrio
from pyogrio.raw import read as ogr_read
from pyproj import CRS, Transformer
from shapely import force_2d, from_wkb, transform
from shapely.geometry import Point, Polygon, MultiPolygon, box, mapping, shape

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from generic_point_review import analyze_points
from generic_area_allocation import allocate_area
from generic_review_gpkg import export_review_gpkg


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def key(role,i):
    return f"{role}-{i+1:06d}"


def close(got, expected, *, abs_tol=1e-6, rel_tol=1e-9):
    assert math.isclose(got,expected,abs_tol=abs_tol,rel_tol=rel_tol),(got,expected)


def proj(g, src, dst):
    if CRS.from_user_input(src).equals(CRS.from_user_input(dst),ignore_axis_order=True):
        return g
    f=Transformer.from_crs(src,dst,always_xy=True).transform
    return transform(g,f,interleaved=False)


def feature(uid, geom, properties=None):
    return {"type":"Feature","id":uid,"geometry":mapping(geom) if geom is not None else None,
            "properties":{"unrelated_raw_canary":"DO_NOT_EXPORT_THIS_ATTRIBUTE",**(properties or {})}}


def collection(features):
    return {"type":"FeatureCollection","features":features}


def native(features, invalid):
    return [None if i in invalid else force_2d(shape(f["geometry"])) for i,f in enumerate(features)]


def decode_gpkg(blob, srs_id):
    assert blob[:2]==b"GP" and blob[2]==0
    flags=blob[3]
    assert flags&1 and not (flags&0xe0),flags
    assert (flags>>1)&7==1,flags
    assert not flags&16,"NULL, not encoded empty geometry, expected"
    assert struct.unpack_from("<i",blob,4)[0]==srs_id
    geom=from_wkb(blob[40:])
    assert not geom.is_empty and geom.is_valid and not geom.has_z
    xmin,xmax,ymin,ymax=struct.unpack_from("<dddd",blob,8)
    assert (xmin,ymin,xmax,ymax)==geom.bounds
    return geom


def db_checks(db, feature_tables, attribute_tables):
    assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert db.execute("PRAGMA application_id").fetchone()[0]==0x47504b47
    assert db.execute("PRAGMA user_version").fetchone()[0]>=10200
    schema=dict(db.execute("SELECT table_name,data_type FROM gpkg_contents"))
    assert schema=={**dict.fromkeys(feature_tables,"features"),**dict.fromkeys(attribute_tables,"attributes")},schema
    assert {r[0] for r in db.execute("SELECT table_name FROM gpkg_geometry_columns")}==set(feature_tables)
    assert {-1,0,4326}.issubset({r[0] for r in db.execute("SELECT srs_id FROM gpkg_spatial_ref_sys")})


def read_features(path,db,table,role,original,crs,sha,invalid=()):
    key_col=role+"_key"
    input_features=original["features"]
    expected=native(input_features,invalid)
    metadata=db.execute("SELECT column_name,geometry_type_name,srs_id,z,m FROM gpkg_geometry_columns WHERE table_name=?",(table,)).fetchone()
    assert metadata and metadata[0]=="geom" and metadata[3:]==(0,0),metadata
    srs_id=metadata[2]
    srs=db.execute("SELECT organization,organization_coordsys_id,definition FROM gpkg_spatial_ref_sys WHERE srs_id=?",(srs_id,)).fetchone()
    assert srs and CRS.from_wkt(srs[2]).equals(CRS.from_user_input(crs),ignore_axis_order=True),(srs,crs)
    layer_srs=db.execute("SELECT srs_id FROM gpkg_contents WHERE table_name=?",(table,)).fetchone()[0]
    assert layer_srs==srs_id
    types={g.geom_type.upper() for g in expected if g is not None}
    assert metadata[1] in (types if len(types)==1 else {"GEOMETRY"}) or not types,metadata
    rows={r[key_col]:r for r in db.execute(f'SELECT * FROM "{table}"')}
    assert set(rows)=={key(role,i) for i in range(len(expected))}
    assert "unrelated_raw_canary" not in db.execute(f'SELECT sql FROM sqlite_master WHERE name=?',(table,)).fetchone()[0]
    assert len(rows)==len(expected)
    # Independent GDAL read: actual named layer, materialized WKB plus stable case key.
    info=pyogrio.read_info(path,layer=table,force_feature_count=True)
    assert info["features"]==len(expected)
    assert CRS.from_user_input(info["crs"]).equals(CRS.from_user_input(crs),ignore_axis_order=True)
    meta,fids,geom_wkb,attrs=ogr_read(path,layer=table,columns=[key_col],return_fids=True)
    assert len(fids)==len(expected) and len(geom_wkb)==len(expected)
    fields=list(meta["fields"]); assert key_col in fields
    gdal_rows=dict(zip(attrs[fields.index(key_col)],geom_wkb))
    assert set(gdal_rows)==set(rows)
    for i,feature_ in enumerate(input_features):
        k=key(role,i);row=rows[k]
        decoded_id=json.loads(row["source_id_json"])
        assert type(decoded_id)==type(feature_.get("id")) and decoded_id==feature_.get("id"),(decoded_id,feature_.get("id"))
        assert row["audit_sha256"]==sha
        assert CRS.from_user_input(row["native_crs"]).equals(CRS.from_user_input(crs),ignore_axis_order=True)
        if expected[i] is None:
            assert row["geom"] is None and gdal_rows[k] is None,(k,row["geom"],gdal_rows[k])
        else:
            assert row["geom"] is not None
            g=decode_gpkg(row["geom"],srs_id)
            assert g.equals_exact(expected[i],0),k
            assert from_wkb(gdal_rows[k]).equals_exact(expected[i],0),("GDAL",k)
    return rows,expected


def summaries(path,db,sha,mode,edge_table):
    rows=list(db.execute("SELECT * FROM export_summary"))
    assert rows and all(r["audit_sha256"]==sha for r in rows)
    assert {"metadata","counts","config","export"}.issubset({r["section"] for r in rows})
    assert all(r["audit_sha256"]==sha for r in db.execute("SELECT * FROM warnings"))
    for table in (edge_table,"export_summary","warnings"):
        meta,_,_,fields=ogr_read(path,layer=table,read_geometry=False)
        assert meta is not None
        assert len(fields[0])==db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
    result={(r["section"],r["key"]):json.loads(r["value_json"]) for r in rows}
    return result


def write(out,mode,payload,result,notes):
    response=export_review_gpkg({"mode":mode,"payload":payload,"audit_sha256":result["sha256"],"review_notes":notes})
    assert response["encoding"]=="base64"
    raw=base64.b64decode(response["data"],validate=True)
    assert raw.startswith(b"SQLite format 3\x00")
    assert b"DO_NOT_EXPORT_THIS_ATTRIBUTE" not in raw
    out.write_bytes(raw)
    return response


def point_reference(out,payload,invalid_points=(),invalid_polygons=(),browser_note=None):
    # Analyzer supplies only audit seal and the documented local metric CRS; expected
    # statuses and edges below are computed solely from originals using brute force.
    result=analyze_points(**payload)
    sha=result["sha256"]
    notes={key("point",0):"review — unresolved proof only"}
    if browser_note is None:write(out,"point",payload,result,notes)
    pcrs=result["metadata"]["point_crs"];gcrs=result["metadata"]["polygon_crs"]
    metric=result["metadata"]["distance_crs"]
    with sqlite3.connect(out) as db:
        db.row_factory=sqlite3.Row
        db_checks(db,["point_review","polygon_review"],["candidate_edges","export_summary","warnings"])
        prows,pnative=read_features(out,db,"point_review","point",payload["point_collection"],pcrs,sha,invalid_points)
        grows,gnative=read_features(out,db,"polygon_review","polygon",payload["polygon_collection"],gcrs,sha,invalid_polygons)
        if browser_note is None:assert prows[key("point",0)]["review_note"]==notes[key("point",0)]
        else:assert sum(r["review_note"]==browser_note for r in prows.values())==1
        summary=summaries(out,db,sha,"point","candidate_edges")
        assert CRS.from_user_input(summary["metadata","distance_crs"]).equals(CRS.from_user_input(metric),ignore_axis_order=True)
        projected=[None if g is None else proj(proj(g,gcrs,4326),4326,metric) for g in gnative]
        expected_edges={};status_by_point={};poly_counts=defaultdict(Counter)
        for i,p in enumerate(pnative):
            pk=key("point",i);rows=[]
            if p is None:state="invalid"
            else:
                native_point=proj(p,pcrs,gcrs)
                for j,g in enumerate(gnative):
                    if g is not None and g.covers(native_point):
                        rows.append((key("polygon",j),"interior" if g.contains(native_point) else "boundary",0.0))
                if rows:state="multiple_candidates" if len(rows)>1 else rows[0][1]+"_unique"
                else:
                    if payload["radius_m"]>0:
                        mpoint=proj(proj(p,pcrs,4326),4326,metric)
                        for j,g in enumerate(projected):
                            if g is not None:
                                d=g.distance(mpoint)
                                if d<=payload["radius_m"]:rows.append((key("polygon",j),"within_radius",d))
                    state="nearest_candidate" if rows else "no_candidate"
            status_by_point[pk]=state
            assert prows[pk]["status"]==state and prows[pk]["candidate_count"]==len(rows),(pk,state,prows[pk]["status"])
            if rows:close(prows[pk]["nearest_distance_m"],min(r[2] for r in rows))
            else:assert prows[pk]["nearest_distance_m"] is None
            for gk,kind,d in rows:
                expected_edges[pk,gk]=(kind,d,state)
                poly_counts[gk][state]+=1
                poly_counts[gk]["cover" if kind!="within_radius" else "radius"]+=1
                if state=="nearest_candidate" and len(rows)>1:poly_counts[gk]["nearest_competing"]+=1
        edges=list(db.execute("SELECT * FROM candidate_edges"))
        assert len(edges)==len(expected_edges)
        assert len({(e["point_key"],e["polygon_key"]) for e in edges})==len(edges)
        for e in edges:
            pk,gk=e["point_key"],e["polygon_key"]
            assert pk in prows and gk in grows and e["audit_sha256"]==sha
            relation,d,state=expected_edges[pk,gk]
            assert e["relation"]==relation and e["point_status"]==state
            close(e["distance_m"],d)
        for gk,g in grows.items():
            c=poly_counts[gk]
            assert g["covering_point_count"]==c["cover"] and g["radius_candidate_point_count"]==c["radius"]
            for state in ("interior_unique","boundary_unique","multiple_candidates","nearest_candidate","nearest_competing"):
                assert g[state+"_count"]==c[state],(gk,state,g[state+"_count"],c[state])
            assert g["zero_direct_covering_points"]==(None if g["geom"] is None else int(not c["cover"]))
            assert g["zero_unique_interior_points"]==(None if g["geom"] is None else int(not c["interior_unique"]))
        counts=dict(Counter(status_by_point.values()))
    return dict(audit_sha=sha,points=len(prows),polygons=len(grows),candidate_edges=len(edges),states=counts,
                null_points=len(invalid_points),null_polygons=len(invalid_polygons),gdal_layers=2,
                gpkg_sha256=hashlib.sha256(out.read_bytes()).hexdigest())


def area_reference(out,payload,browser_note=None):
    result=allocate_area(**payload);sha=result["sha256"]
    notes={key("source",0):"review — keep residual"}
    if browser_note is None:write(out,"area",payload,result,notes)
    scrs=result["metadata"]["source_crs"];tcrs=result["metadata"]["target_crs"];metric=result["metadata"]["area_crs"]
    with sqlite3.connect(out) as db:
        db.row_factory=sqlite3.Row
        db_checks(db,["source_allocation","target_allocation"],["allocation_edges","outside_target_overlaps","export_summary","warnings"])
        srows,snative=read_features(out,db,"source_allocation","source",payload["source_collection"],scrs,sha)
        trows,tnative=read_features(out,db,"target_allocation","target",payload["target_collection"],tcrs,sha)
        if browser_note is None:assert srows[key("source",0)]["review_note"]==notes[key("source",0)]
        else:assert sum(r["review_note"]==browser_note for r in srows.values())==1
        summary=summaries(out,db,sha,"area","allocation_edges")
        assert CRS.from_user_input(summary["metadata","area_crs"]).equals(CRS.from_user_input(metric),ignore_axis_order=True)
        sg=[proj(proj(g,scrs,4326),4326,metric) for g in snative]
        tg=[proj(proj(g,tcrs,4326),4326,metric) for g in tnative]
        values=[f["properties"][payload["field"]] for f in payload["source_collection"]["features"]]
        expected={};source_edges=defaultdict(list);target_edges=defaultdict(list)
        for i,s in enumerate(sg):
            for j,t in enumerate(tg):
                a=s.intersection(t).area
                if a>0:
                    sk,tk=key("source",i),key("target",j)
                    edge=(a,a/s.area,a/s.area*values[i])
                    expected[sk,tk]=edge;source_edges[sk].append(edge);target_edges[tk].append(edge)
        got=list(db.execute("SELECT * FROM allocation_edges"))
        assert len(got)==len(expected) and len({(r["source_key"],r["target_key"]) for r in got})==len(got)
        for e in got:
            sk,tk=e["source_key"],e["target_key"]
            assert sk in srows and tk in trows and e["audit_sha256"]==sha
            for field,value in zip(("intersection_area_m2","weight","allocation_estimate"),expected[sk,tk]):close(e[field],value)
        allocated=math.fsum(e[2] for e in expected.values())
        residual=0.0
        for i,s in enumerate(sg):
            sk=key("source",i);row=srows[sk];eg=source_edges[sk]
            overlap=math.fsum(e[0] for e in eg);est=math.fsum(e[2] for e in eg)
            for column,value in (("source_value",values[i]),("area_m2",s.area),("intersection_area_m2",overlap),("coverage_fraction",overlap/s.area),("residual_fraction",1-overlap/s.area),("allocated_estimate",est),("residual_total",values[i]-est)):close(row[column],value)
            residual+=values[i]-est
            assert row["edge_count"]==len(eg)
        for j,t in enumerate(tg):
            tk=key("target",j);row=trows[tk];eg=target_edges[tk]
            overlap=math.fsum(e[0] for e in eg);est=math.fsum(e[2] for e in eg)
            for column,value in (("area_m2",t.area),("intersection_area_m2",overlap),("coverage_fraction",overlap/t.area),("allocated_estimate",est)):close(row[column],value)
            assert row["edge_count"]==len(eg)
        outside_expected={}
        for i,g in enumerate(tg):
            for j in range(i+1,len(tg)):
                cross=g.intersection(tg[j])
                if cross.area>0 and all(cross.intersection(s).area==0 for s in sg):
                    outside_expected[key("target",i),key("target",j)]=cross.area
        diagnostics=list(db.execute("SELECT * FROM outside_target_overlaps"))
        assert len(diagnostics)==len(outside_expected)
        for e in diagnostics:
            assert e["target_key_a"] in trows and e["target_key_b"] in trows and e["audit_sha256"]==sha
            close(e["overlap_area_m2"],outside_expected[e["target_key_a"],e["target_key_b"]])
        close(allocated+residual,math.fsum(values))
        close(summary["totals","source_total"],math.fsum(values))
        close(summary["totals","allocated_total"],allocated)
        close(summary["totals","residual_total"],residual)
        close(summary["totals","target_allocated_total"],allocated)
    return dict(audit_sha=sha,sources=len(srows),targets=len(trows),edges=len(got),source_total=math.fsum(values),
                allocated_estimate=allocated,residual=residual,outside_overlap_count=len(diagnostics),
                gdal_layers=2,gpkg_sha256=hashlib.sha256(out.read_bytes()).hexdigest())


def synthetic_point(mixed=False):
    x,y=583000,4500000
    a=box(x,y,x+100,y+100)
    hole=Polygon(box(x+150,y,x+250,y+100).exterior.coords,[box(x+180,y+30,x+220,y+70).exterior.coords])
    m=MultiPolygon([box(x+300,y,x+350,y+50),box(x+370,y+10,x+400,y+60)])
    bow=Polygon([(x+600,y),(x+650,y+50),(x+600,y+50),(x+650,y),(x+600,y)])
    geoms=[a,box(x+50,y+25,x+125,y+75),hole,m,None,bow]
    inputs=[Point(x+10,y+10),Point(x,y+20),Point(x+75,y+50),Point(x+200,y+50),Point(x+320,y+20),
            Point(x+130,y+50),Point(x+1000,y),None,Point(x+10,y+10,5)]
    pcrs="EPSG:4326" if mixed else "EPSG:32618"
    if mixed:
        inputs=[None if g is None else proj(g,32618,4326) for g in inputs]
    p=collection([feature(i if i%2 else str(i),g) for i,g in enumerate(inputs)])
    q=collection([feature(i,g) for i,g in enumerate(geoms)])
    return dict(point_collection=p,polygon_collection=q,point_crs=pcrs,polygon_crs="EPSG:32618",
                radius_m=25,point_semantics="representative")


def synthetic_area(empty=False):
    x,y=583000,4500000
    hole=Polygon(box(x,y,x+100,y+100).exterior.coords,[box(x+40,y+40,x+60,y+60).exterior.coords])
    m=MultiPolygon([box(x+200,y,x+250,y+50),box(x+270,y+10,x+300,y+60)])
    src=collection([feature("S-hole",hole,{"count":100}),feature(30,m,{"count":60}),feature("zero",box(x+500,y,x+550,y+50),{"count":0})])
    geoms=[box(x+10,y+10,x+30,y+90),box(x+205,y+5,x+245,y+45),
           box(x+700,y,x+740,y+40),box(x+730,y+10,x+770,y+50)]
    if empty:geoms=[]
    tgt=collection([feature("T"+str(i),proj(g,32618,4326)) for i,g in enumerate(geoms)])
    return dict(source_collection=src,target_collection=tgt,source_crs="EPSG:32618",target_crs="EPSG:4326",field="count",semantics="additive_total")


def main():
    out=Path(sys.argv[1]).resolve();nyc=Path(sys.argv[2]).resolve();area=Path(sys.argv[3]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    cases={}
    cases["real_point"]=point_reference(out/"real-point.gpkg",dict(point_collection=load(nyc/"osm-tagged-points.geojson"),polygon_collection=load(nyc/"nyc-primary.geojson"),point_crs=None,polygon_crs=None,radius_m=25,point_semantics="representative"))
    assert cases["real_point"]["points"]==102 and cases["real_point"]["polygons"]==39
    for mixed in (False,True):
        label="point_mixed_crs" if mixed else "point_synthetic"
        cases[label]=point_reference(out/(label+".gpkg"),synthetic_point(mixed),invalid_points=(7,),invalid_polygons=(4,5))
    custom=synthetic_point()
    crs="+proj=aeqd +lat_0=40.65 +lon_0=-74.02 +datum=WGS84 +units=m +no_defs +type=crs"
    for f in custom["point_collection"]["features"]:
        if f["geometry"] is not None:f["geometry"]=mapping(proj(shape(f["geometry"]),32618,crs))
    custom["point_crs"]=crs
    cases["point_custom_crs"]=point_reference(out/"point-custom-crs.gpkg",custom,invalid_points=(7,),invalid_polygons=(4,5))
    assert cases["point_synthetic"]["states"]["boundary_unique"]==1
    assert cases["point_synthetic"]["states"]["multiple_candidates"]>=1
    assert cases["point_synthetic"]["states"]["nearest_candidate"]>=1
    cases["real_area"]=area_reference(out/"real-area.gpkg",dict(source_collection=load(area/"census-tracts.geojson"),target_collection=load(area/"voting-districts.geojson"),source_crs=None,target_crs=None,field="POP100",semantics="additive_total"))
    assert cases["real_area"]["sources"]==2 and cases["real_area"]["targets"]==4 and cases["real_area"]["edges"]==7 and cases["real_area"]["source_total"]==8415
    cases["area_synthetic_mixed_crs"]=area_reference(out/"area-mixed.gpkg",synthetic_area())
    cases["area_empty_target"]=area_reference(out/"area-empty.gpkg",synthetic_area(empty=True))
    assert cases["area_synthetic_mixed_crs"]["outside_overlap_count"]==1
    assert cases["area_empty_target"]["residual"]==160
    if len(sys.argv)>4:
        browser=Path(sys.argv[4]).resolve()
        bpoint=dict(point_collection=load(nyc/"osm-tagged-points.geojson"),polygon_collection=load(nyc/"nyc-primary.geojson"),point_crs=None,polygon_crs=None,radius_m=0,point_semantics="representative")
        barea=dict(source_collection=load(area/"census-tracts.geojson"),target_collection=load(area/"voting-districts.geojson"),source_crs=None,target_crs=None,field="POP100",semantics="additive_total")
        for suffix in ("real","reopened"):
            cases["browser_point_"+suffix]=point_reference(browser/("point-"+suffix+".gpkg"),bpoint,browser_note="Public point GIS review note")
            assert cases["browser_point_"+suffix]["candidate_edges"]==47
            cases["browser_area_"+suffix]=area_reference(browser/("area-"+suffix+".gpkg"),barea,browser_note="Public area allocation review note")
            assert cases["browser_area_"+suffix]["edges"]==7
        # Compare actual business tables after reopening, ignoring only container
        # metadata timestamps; notes, geometry bytes, stable keys and edges are exact.
        for mode,tables in (("point",("point_review","polygon_review","candidate_edges","export_summary","warnings")),
                            ("area",("source_allocation","target_allocation","allocation_edges","outside_target_overlaps","export_summary","warnings"))):
            with sqlite3.connect(browser/(mode+"-real.gpkg")) as first,sqlite3.connect(browser/(mode+"-reopened.gpkg")) as reopened:
                for table in tables:
                    assert first.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()==reopened.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall(),(mode,table)
        cases["browser_reopened_business_tables_exact"]=True
    report=dict(status="PASS",reader="pyogrio / bundled GDAL",reader_version=pyogrio.__version__,gdal_version=pyogrio.__gdal_version__,
                evidence=cases,source_attribution=["City of New York, OTI: https://data.cityofnewyork.us/d/5zhs-2jue",
                "OpenStreetMap contributors, ODbL 1.0: https://www.openstreetmap.org/copyright",
                "U.S. Census Bureau TIGERweb Census2020: https://www.census.gov/about/policies/citation.html"],
                limitations=["Computed point/polygon relationships are not entity identity or accuracy measures.",
                "Area allocation is modelled uniform-area estimate, not observed target populations.",
                "GDAL layer read verified; QGIS desktop was not run."])
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
