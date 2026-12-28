import base64
import json
import math
import sqlite3
import struct
import unittest
from unittest.mock import patch
from pyproj import CRS,Transformer
from shapely import force_2d,from_wkb
from shapely.geometry import Point,box,Polygon,MultiPolygon,mapping,shape
from generic_review_gpkg import export_review_gpkg
from generic_point_review import analyze_points
from generic_area_allocation import allocate_area
from generic_review_project import synthetic_payload

X,Y=500000,5000000
UTM="EPSG:32631"

def fc(*features):return {"type":"FeatureCollection","features":list(features)}
def feat(geom,id=None,props=None):
    row={"type":"Feature","geometry":mapping(geom) if geom is not None else None,"properties":props or {}}
    if id is not None:row["id"]=id
    return row

def pt(x,y,id=None,props=None):return feat(Point(X+x,Y+y),id,props)
def poly(x,y,x2,y2,id=None,props=None):return feat(box(X+x,Y+y,X+x2,Y+y2),id,props)

def point_payload(p,g,pc=UTM,gc=UTM,radius=0):
    return {"point_collection":p,"polygon_collection":g,"point_crs":pc,"polygon_crs":gc,"radius_m":radius,"point_semantics":"observation"}
def area_payload(s,t,sc=UTM,tc=UTM):
    return {"source_collection":s,"target_collection":t,"source_crs":sc,"target_crs":tc,"field":"population","semantics":"additive_total"}
def make(mode,payload,notes=None):
    result=analyze_points(**payload) if mode=="point" else allocate_area(**payload)
    request={"mode":mode,"payload":payload,"audit_sha256":result["sha256"],"review_notes":notes or {}}
    response=export_review_gpkg(request);raw=base64.b64decode(response["data"],validate=True)
    db=sqlite3.connect(":memory:");db.deserialize(raw);db.row_factory=sqlite3.Row
    return result,response,raw,db

def decode_geom(blob,expected_srs):
    magic,version,flags,srs,minx,maxx,miny,maxy=struct.unpack("<2sBBi4d",blob[:40])
    assert magic==b"GP" and version==0 and flags==3 and srs==expected_srs
    g=from_wkb(blob[40:]);assert not g.has_z and not g.has_m
    assert g.bounds==(minx,miny,maxx,maxy)
    return g

def summary(db,section,key):
    row=db.execute("SELECT value_json FROM export_summary WHERE section=? AND key=?",(section,key)).fetchone()
    return json.loads(row[0])

class ReviewGpkgTests(unittest.TestCase):
    def package(self,db,features,attrs):
        self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0],0x47504B47)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],10300)
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
        self.assertEqual({r[0] for r in db.execute("SELECT table_name FROM gpkg_contents WHERE data_type='features'")},set(features))
        self.assertEqual({r[0] for r in db.execute("SELECT table_name FROM gpkg_contents WHERE data_type='attributes'")},set(attrs))
        self.assertEqual({r[0] for r in db.execute("SELECT table_name FROM gpkg_geometry_columns WHERE z=0 AND m=0")},set(features))

    def test_point_boundary_multi_nearest_null_native_schema_and_reverse_counts(self):
        # Original mixed polygon types and a hole; invalid rows must remain as NULL.
        multi=MultiPolygon([box(X+25,Y,X+35,Y+10),box(X+40,Y,X+45,Y+5)])
        shell=[(X+60,Y),(X+80,Y),(X+80,Y+20),(X+60,Y+20),(X+60,Y)]
        hole=[(X+65,Y+5),(X+75,Y+5),(X+75,Y+15),(X+65,Y+15),(X+65,Y+5)]
        g=fc(poly(0,0,10,10,1,{"private":"PRIVATE_ATTR"}),poly(7,7,15,15,"1"),feat(multi,"multi"),feat(Polygon(shell,[hole]),"hole"),feat(None,"bad polygon"))
        p=fc(pt(1,1,1,{"private":"PRIVATE_ATTR"}),pt(0,3,"edge"),pt(8,8,"multi"),pt(17,7,"near"),pt(100,100,"none"),feat(None,"bad point"),feat(Point(X+26,Y+1,19),"3d"))
        result,response,raw,db=make("point",point_payload(p,g,radius=5),{"point-000001":"Review 中文"})
        try:
            self.package(db,["point_review","polygon_review"],["candidate_edges","export_summary","warnings"])
            self.assertNotIn(b"PRIVATE_ATTR",raw)
            self.assertEqual(response["counts"]["point_review"],len(p["features"]))
            self.assertEqual(response["counts"]["polygon_review"],len(g["features"]))
            self.assertEqual(response["counts"]["null_geometry_rows"],2)
            self.assertEqual(response["counts"]["candidate_edges"],result["counts"]["candidate_edges"])
            self.assertEqual(db.execute("SELECT geometry_type_name FROM gpkg_geometry_columns WHERE table_name='polygon_review'").fetchone()[0],"GEOMETRY")
            self.assertEqual(db.execute("SELECT geometry_type_name FROM gpkg_geometry_columns WHERE table_name='point_review'").fetchone()[0],"POINT")
            for table,original,rows,key in (("point_review",p,result["cases"],"point_key"),("polygon_review",g,result["polygons"],"polygon_key")):
                actual=list(db.execute(f"SELECT * FROM {table} ORDER BY fid"));self.assertEqual(len(actual),len(rows))
                for r,expected,feature in zip(actual,rows,original["features"]):
                    self.assertEqual(r[key],expected[key]);self.assertEqual(json.loads(r["source_id_json"]),expected["source_id"])
                    self.assertEqual(r["audit_sha256"],result["sha256"])
                    if expected["status"]=="invalid":self.assertIsNone(r["geom"]);continue
                    geom=decode_geom(r["geom"],32631)
                    self.assertTrue(geom.equals_exact(force_2d(shape(feature["geometry"])),0))
            self.assertEqual(db.execute("SELECT review_note FROM point_review WHERE point_key='point-000001'").fetchone()[0],"Review 中文")
            edges=[tuple(r) for r in db.execute("SELECT point_key,polygon_key,relation,distance_m FROM candidate_edges ORDER BY id")]
            expect=[(case["point_key"],e["polygon_key"],e["relation"],e["distance_m"]) for case in result["cases"] for e in case["candidates"]]
            self.assertEqual(edges,expect)
            self.assertEqual(summary(db,"counts","candidate_edges"),len(edges))
            self.assertFalse(summary(db,"export","source_properties_included"))
            self.assertEqual(summary(db,"export","geometry_dimension"),2)
            self.assertEqual(summary(db,"config","radius_m"),5)
            self.assertEqual(db.execute("SELECT typeof(distance_m) FROM candidate_edges LIMIT 1").fetchone()[0],"real")
        finally:db.close()

    def test_mixed_crs_native_wkb_without_reprojected_coordinates(self):
        tr=Transformer.from_crs(UTM,"EPSG:4326",always_xy=True)
        p=fc(feat(Point(*tr.transform(X+3,Y+3)),"WGS"));g=fc(poly(0,0,10,10,"UTM"))
        r,response,raw,db=make("point",point_payload(p,g,pc=None))
        try:
            self.assertEqual(r["cases"][0]["status"],"interior_unique")
            sr=dict(db.execute("SELECT table_name,srs_id FROM gpkg_geometry_columns"))
            self.assertEqual(sr,{"point_review":4326,"polygon_review":32631})
            for table,feature in (("point_review",p["features"][0]),("polygon_review",g["features"][0])):
                blob=db.execute(f"SELECT geom FROM {table}").fetchone()[0]
                self.assertTrue(decode_geom(blob,sr[table]).equals_exact(shape(feature["geometry"]),0))
            for sid in sr.values():
                wkt=db.execute("SELECT definition FROM gpkg_spatial_ref_sys WHERE srs_id=?",(sid,)).fetchone()[0]
                self.assertTrue(CRS.from_wkt(wkt).equals(CRS.from_epsg(sid),ignore_axis_order=True))
        finally:db.close()

    def test_distinct_custom_crs_exact_roundtrip_no_epsg_alias(self):
        a="+proj=aeqd +lat_0=45 +lon_0=3 +datum=WGS84 +units=m +no_defs +type=crs"
        b="+proj=aeqd +lat_0=45.01 +lon_0=3.01 +datum=WGS84 +units=m +no_defs +type=crs"
        tr=Transformer.from_crs(a,b,always_xy=True);x,y=tr.transform(0,0)
        p=fc(feat(Point(0,0),"a"));g=fc(feat(box(x-5,y-5,x+5,y+5),"b"))
        r,response,raw,db=make("point",point_payload(p,g,a,b))
        try:
            self.assertEqual(r["cases"][0]["status"],"interior_unique")
            sr=dict(db.execute("SELECT table_name,srs_id FROM gpkg_geometry_columns"))
            self.assertNotEqual(sr["point_review"],sr["polygon_review"])
            for table,crs in (("point_review",a),("polygon_review",b)):
                sid=sr[table];org,wkt=db.execute("SELECT organization,definition FROM gpkg_spatial_ref_sys WHERE srs_id=?",(sid,)).fetchone()
                self.assertEqual(org,"NONE");self.assertNotEqual(sid,4326)
                self.assertTrue(CRS.from_wkt(wkt).equals(CRS.from_user_input(crs),ignore_axis_order=True))
        finally:db.close()

    def test_empty_layers_and_all_invalid_rows(self):
        for p,g in ((fc(),fc()),(fc(feat(None,"bad")),fc(feat(None,"bad poly")))):
            r,res,raw,db=make("point",point_payload(p,g,pc=None,gc=None))
            try:
                self.package(db,["point_review","polygon_review"],["candidate_edges","export_summary","warnings"])
                self.assertEqual(res["counts"]["null_geometry_rows"],len(p["features"])+len(g["features"]))
                self.assertEqual(db.execute("SELECT count(*) FROM candidate_edges").fetchone()[0],0)
                for table in ("point_review","polygon_review"):
                    self.assertEqual(tuple(db.execute("SELECT min_x,min_y,max_x,max_y FROM gpkg_contents WHERE table_name=?",(table,)).fetchone()),(None,None,None,None))
            finally:db.close()

    def test_area_weights_residual_zero_and_outside_overlap_native_geometry(self):
        s=fc(poly(0,0,100,100,"source1",{"population":100,"secret":"PRIVATE_ATTR"}),poly(200,0,300,100,"zero",{"population":0}),poly(400,0,500,100,"uncovered",{"population":50}))
        t=fc(poly(0,0,50,100,"half"),poly(50,0,75,100,"quarter"),poly(200,0,300,100,"zero covered"),poly(600,0,700,100,"empty"),poly(650,0,750,100,"outside overlap"))
        r,res,raw,db=make("area",area_payload(s,t),{"source-000003":"not covered"})
        try:
            self.package(db,["source_allocation","target_allocation"],["allocation_edges","outside_target_overlaps","export_summary","warnings"])
            self.assertNotIn(b"PRIVATE_ATTR",raw)
            self.assertEqual(res["counts"]["outside_target_overlaps"],1)
            expect=[(e["source_key"],e["target_key"],e["intersection_area_m2"],e["weight"],e["allocation"]) for e in r["edges"]]
            actual=[tuple(row) for row in db.execute("SELECT source_key,target_key,intersection_area_m2,weight,allocation_estimate FROM allocation_edges ORDER BY id")]
            self.assertEqual(actual,expect)
            for table,original,key,rows in (("source_allocation",s,"source_key",r["sources"]),("target_allocation",t,"target_key",r["targets"])):
                for actual,feature,expected in zip(db.execute(f"SELECT * FROM {table} ORDER BY fid"),original["features"],rows):
                    self.assertEqual(actual[key],expected[key]);self.assertTrue(decode_geom(actual["geom"],32631).equals_exact(shape(feature["geometry"]),0))
                    self.assertEqual(actual["allocated_estimate"],expected["allocated"])
                    self.assertEqual(actual["coverage_fraction"],expected["coverage_fraction"])
            self.assertEqual(db.execute("SELECT coverage_status,allocated_estimate FROM target_allocation WHERE target_key='target-000003'").fetchone()[0],"full_coverage")
            self.assertEqual(db.execute("SELECT coverage_status,allocated_estimate FROM target_allocation WHERE target_key='target-000004'").fetchone()[0],"no_coverage")
            v,a,residual=tuple(db.execute("SELECT sum(source_value),sum(allocated_estimate),sum(residual_total) FROM source_allocation").fetchone())
            self.assertTrue(math.isclose(v,a+residual,abs_tol=r["totals"]["tolerance"]))
            self.assertEqual(summary(db,"totals","source_total"),r["totals"]["source_total"])
            self.assertEqual(summary(db,"totals","residual_total"),r["totals"]["residual_total"])
            self.assertEqual(db.execute("SELECT typeof(source_value),typeof(allocated_estimate),typeof(residual_total) FROM source_allocation LIMIT 1").fetchone()[:],("real","real","real"))
            self.assertEqual(db.execute("SELECT review_note FROM source_allocation WHERE source_key='source-000003'").fetchone()[0],"not covered")
        finally:db.close()

    def test_area_empty_targets_complete_unallocated(self):
        s=fc(poly(0,0,100,100,"source",{"population":25}));r,res,raw,db=make("area",area_payload(s,fc()))
        try:
            self.assertEqual(res["counts"]["target_allocation"],0)
            self.assertEqual(res["counts"]["allocation_edges"],0)
            self.assertEqual(db.execute("SELECT residual_total FROM source_allocation").fetchone()[0],25)
            self.assertEqual(summary(db,"totals","allocated_total"),0)
        finally:db.close()

    def test_wrong_audit_notes_or_scope_refused_and_size_limit(self):
        p=synthetic_payload("point");r=analyze_points(**p)
        request={"mode":"point","payload":p,"audit_sha256":r["sha256"],"review_notes":{}}
        for changed in ({**request,"audit_sha256":"0"*64},{**request,"review_notes":{"bad":"x"}},
                        {**request,"review_notes":{"point-000001":42}},{**request,"scope":"filtered"}):
            with self.assertRaises(ValueError):export_review_gpkg(changed)
        changed={**request,"payload":{**p,"radius_m":3}}
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            export_review_gpkg(changed)
        with patch("generic_review_gpkg.MAX_GPKG_BYTES",4096):
            with self.assertRaisesRegex(ValueError,"delivery limit"):
                export_review_gpkg(request)

if __name__=="__main__":unittest.main()
