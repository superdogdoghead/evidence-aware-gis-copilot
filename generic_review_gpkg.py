"""Native GeoPackage 1.3 review delivery for point and area audits.

Recompute the original audit, export all feature/edge rows, preserve native XY
geometry and typed source IDs, and omit arbitrary source attributes. Invalid
point/polygon geometry is deliberately SQL NULL, never silently repaired.
See https://www.geopackage.org/spec130/index.html and GDAL GPKG driver docs.
"""
import base64
from datetime import datetime, timezone
import math
import sqlite3

from pyproj import CRS
from pyproj.exceptions import ProjError
from shapely import force_2d
from shapely.geometry import shape
from shapely.errors import GEOSException

from generic_export import _init_gpkg_schema, _gpkg_blob
from generic_point_review import _json, _bounds_finite
from generic_review_project import _mode, _object, _payload, _checked_audit, _keys, _notes

MAX_GPKG_BYTES=64*1024*1024
REQUEST_KEYS={"mode","payload","audit_sha256","review_notes"}
POINT_FIELDS={"point_key":"TEXT NOT NULL UNIQUE","source_id_json":"TEXT NOT NULL","native_crs":"TEXT NOT NULL",
              "audit_sha256":"TEXT NOT NULL","status":"TEXT NOT NULL","invalid_reason":"TEXT",
              "duplicate_id":"INTEGER NOT NULL","duplicate_geometry":"INTEGER NOT NULL","precision_notice":"INTEGER NOT NULL",
              "candidate_count":"INTEGER NOT NULL","nearest_distance_m":"REAL","review_note":"TEXT NOT NULL"}
POLYGON_FIELDS={"polygon_key":"TEXT NOT NULL UNIQUE","source_id_json":"TEXT NOT NULL","native_crs":"TEXT NOT NULL",
                "audit_sha256":"TEXT NOT NULL","status":"TEXT NOT NULL","invalid_reason":"TEXT",
                "duplicate_id":"INTEGER NOT NULL","duplicate_geometry":"INTEGER NOT NULL","covering_point_count":"INTEGER NOT NULL",
                "radius_candidate_point_count":"INTEGER NOT NULL","interior_unique_count":"INTEGER NOT NULL","boundary_unique_count":"INTEGER NOT NULL",
                "multiple_candidates_count":"INTEGER NOT NULL","nearest_candidate_count":"INTEGER NOT NULL","nearest_competing_count":"INTEGER NOT NULL",
                "zero_direct_covering_points":"INTEGER","zero_unique_interior_points":"INTEGER"}
SOURCE_FIELDS={"source_key":"TEXT NOT NULL UNIQUE","source_id_json":"TEXT NOT NULL","native_crs":"TEXT NOT NULL",
               "audit_sha256":"TEXT NOT NULL","coverage_status":"TEXT NOT NULL","source_value":"REAL NOT NULL",
               "allocated_estimate":"REAL NOT NULL","residual_total":"REAL NOT NULL","coverage_fraction":"REAL NOT NULL",
               "residual_fraction":"REAL NOT NULL","area_m2":"REAL NOT NULL","intersection_area_m2":"REAL NOT NULL",
               "edge_count":"INTEGER NOT NULL","area_tolerance_m2":"REAL NOT NULL","review_note":"TEXT NOT NULL"}
TARGET_FIELDS={"target_key":"TEXT NOT NULL UNIQUE","source_id_json":"TEXT NOT NULL","native_crs":"TEXT NOT NULL",
               "audit_sha256":"TEXT NOT NULL","coverage_status":"TEXT NOT NULL","allocated_estimate":"REAL NOT NULL",
               "coverage_fraction":"REAL NOT NULL","area_m2":"REAL NOT NULL","intersection_area_m2":"REAL NOT NULL",
               "edge_count":"INTEGER NOT NULL","area_tolerance_m2":"REAL NOT NULL"}
POINT_EDGES={"point_key":"TEXT NOT NULL","polygon_key":"TEXT NOT NULL","relation":"TEXT NOT NULL","distance_m":"REAL NOT NULL",
             "point_status":"TEXT NOT NULL","audit_sha256":"TEXT NOT NULL"}
AREA_EDGES={"source_key":"TEXT NOT NULL","target_key":"TEXT NOT NULL","intersection_area_m2":"REAL NOT NULL",
            "weight":"REAL NOT NULL","allocation_estimate":"REAL NOT NULL","audit_sha256":"TEXT NOT NULL"}
OVERLAPS={"target_key_a":"TEXT NOT NULL","target_key_b":"TEXT NOT NULL","overlap_area_m2":"REAL NOT NULL","audit_sha256":"TEXT NOT NULL"}
SUMMARY_FIELDS={"section":"TEXT NOT NULL","key":"TEXT NOT NULL","value_type":"TEXT NOT NULL","value_json":"TEXT NOT NULL",
                "integer_value":"INTEGER","real_value":"REAL","text_value":"TEXT","audit_sha256":"TEXT NOT NULL"}
WARNING_FIELDS={"warning":"TEXT NOT NULL","audit_sha256":"TEXT NOT NULL"}


def _now():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _crs_spec(text):
    try:
        crs=CRS.from_user_input(text)
        if not (crs.is_projected or crs.is_geographic) or len(crs.axis_info)!=2:
            raise ValueError("Only two-dimensional native CRS supported")
        code=crs.to_epsg()
        exact=code if code is not None and crs.equals(CRS.from_epsg(code),ignore_axis_order=True) else None
        wkt=crs.to_wkt("WKT1_GDAL")
        if not wkt or not CRS.from_wkt(wkt).equals(crs,ignore_axis_order=True):
            raise ValueError("Native CRS cannot be represented faithfully in GeoPackage 1.3 WKT1")
    except (ValueError,ProjError) as exc:
        raise ValueError(f"GeoPackage native CRS is not representable without changing meaning: {text!r}") from exc
    return crs,exact,wkt


def _register_crs(db,texts):
    specs={text:_crs_spec(text) for text in dict.fromkeys(texts)}
    used={-1,0,4326}|{spec[1] for spec in specs.values() if spec[1] is not None}
    resolved={};custom=[];next_id=1000000
    for text,(crs,code,wkt) in specs.items():
        if code is not None:
            srs_id=code;org="EPSG";org_id=code
        else:
            # Equal custom coordinate systems may share an ID; different custom CRSs
            # never alias each other or falsely inherit EPSG:4326.
            previous=next((sid for existing,sid in custom if crs.equals(existing,ignore_axis_order=True)),None)
            if previous is not None:srs_id=previous
            else:
                while next_id in used:next_id+=1
                srs_id=next_id;used.add(srs_id);custom.append((crs,srs_id));next_id+=1
            org="NONE";org_id=srs_id
        db.execute("INSERT OR IGNORE INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)",
                   (crs.name or text,srs_id,org,org_id,wkt,text))
        stored=db.execute("SELECT definition FROM gpkg_spatial_ref_sys WHERE srs_id=?",(srs_id,)).fetchone()[0]
        if not CRS.from_wkt(stored).equals(crs,ignore_axis_order=True):
            raise ValueError("GeoPackage CRS identifier would alias a different coordinate system")
        resolved[text]=srs_id
    return resolved


def _native_geom(row,valid,allowed):
    if not valid:return None
    try:geom=force_2d(shape(row["source_geometry"]))
    except (TypeError,KeyError,ValueError,GEOSException) as exc:
        raise ValueError("Validated audit geometry cannot be reconstructed in native XY") from exc
    if geom.geom_type not in allowed or not _bounds_finite(geom) or not geom.is_valid:
        raise ValueError("Validated audit geometry is invalid in native XY; no geometry repair is performed")
    return geom


def _defs(columns):return ", ".join(f'"{key}" {typ}' for key,typ in columns.items())

def _names(columns):return ", ".join(f'"{key}"' for key in columns)


def _contents(db,table,kind,description,bounds=None,srs=None):
    db.execute("INSERT INTO gpkg_contents VALUES (?,?,?,?,?,?,?,?,?,?)",
               (table,kind,table,description,_now(),*(bounds or (None,None,None,None)),srs))


def _feature_layer(db,table,description,srs,columns,rows,geometry_kind):
    geoms=[g for _,g in rows if g is not None]
    if geometry_kind=="point":geom_type="POINT"
    else:
        types={g.geom_type for g in geoms}
        geom_type="POLYGON" if types=={"Polygon"} else "MULTIPOLYGON" if types=={"MultiPolygon"} else "GEOMETRY"
    # GEOMETRY is the standard declared type for mixed Polygon/MultiPolygon;
    # we intentionally do not convert Polygon to MultiPolygon.
    db.execute(f'CREATE TABLE "{table}" (fid INTEGER PRIMARY KEY AUTOINCREMENT, geom {geom_type}, {_defs(columns)})')
    bounds=(min(g.bounds[0] for g in geoms),min(g.bounds[1] for g in geoms),max(g.bounds[2] for g in geoms),max(g.bounds[3] for g in geoms)) if geoms else None
    _contents(db,table,"features",description,bounds,srs)
    db.execute("INSERT INTO gpkg_geometry_columns VALUES (?,?,?,?,0,0)",(table,"geom",geom_type,srs))
    placeholders=", ".join(["?"]*(1+len(columns)))
    sql=f'INSERT INTO "{table}" (geom, {_names(columns)}) VALUES ({placeholders})'
    db.executemany(sql,((None if geom is None else _gpkg_blob(geom,srs),*(row[key] for key in columns)) for row,geom in rows))
    return len(rows)-len(geoms)


def _attributes(db,table,description,columns,rows,constraints=""):
    db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY AUTOINCREMENT, {_defs(columns)}{constraints})')
    _contents(db,table,"attributes",description)
    sql=f'INSERT INTO "{table}" ({_names(columns)}) VALUES ({", ".join(["?"]*len(columns))})'
    db.executemany(sql,([row[key] for key in columns] for row in rows))


def _bool(value):return None if value is None else int(bool(value))


def _identity(row,key,crs,sha):return {key:row[key],"source_id_json":_json(row["source_id"]),"native_crs":crs,"audit_sha256":sha}


def _assert_zero(db,sql,message):
    if db.execute(sql).fetchone()[0]!=0:raise ValueError(message)


def _point(db,result,notes,srs):
    m=result["metadata"];sha=result["sha256"];pcrs=m["point_crs"];gcrs=m["polygon_crs"]
    prow=[];grow=[];edges=[]
    for case in result["cases"]:
        key=case["point_key"]
        row={**_identity(case,"point_key",pcrs,sha),"status":case["status"],"invalid_reason":case["invalid_reason"],
             "duplicate_id":_bool(case["duplicate_id"]),"duplicate_geometry":_bool(case["duplicate_geometry"]),
             "precision_notice":_bool(case["precision_notice"]),"candidate_count":case["candidate_count"],
             "nearest_distance_m":case["nearest_distance_m"],"review_note":notes.get(key,"")}
        prow.append((row,_native_geom(case,case["status"]!="invalid",{"Point"})))
        edges.extend({"point_key":key,"polygon_key":c["polygon_key"],"relation":c["relation"],"distance_m":c["distance_m"],
                      "point_status":case["status"],"audit_sha256":sha} for c in case["candidates"])
    for face in result["polygons"]:
        counts=face["point_counts_by_evidence"]
        row={**_identity(face,"polygon_key",gcrs,sha),"status":face["status"],"invalid_reason":face["invalid_reason"],
             "duplicate_id":_bool(face["duplicate_id"]),"duplicate_geometry":_bool(face["duplicate_geometry"]),
             "covering_point_count":face["covering_point_count"],"radius_candidate_point_count":face["radius_candidate_point_count"],
             **{name+"_count":counts[name] for name in ("interior_unique","boundary_unique","multiple_candidates","nearest_candidate","nearest_competing")},
             "zero_direct_covering_points":_bool(face["zero_direct_covering_points"]),"zero_unique_interior_points":_bool(face["zero_unique_interior_points"])}
        grow.append((row,_native_geom(face,face["status"]=="valid",{"Polygon","MultiPolygon"})))
    pn=_feature_layer(db,"point_review","All point audit rows; native XY; invalid geometry NULL; no attribute assignment",srs[pcrs],POINT_FIELDS,prow,"point")
    gn=_feature_layer(db,"polygon_review","All polygon evidence rows; native XY; invalid geometry NULL",srs[gcrs],POLYGON_FIELDS,grow,"polygon")
    _attributes(db,"candidate_edges","All point-polygon candidate relations; nearby is not an assignment",POINT_EDGES,edges,
                ', UNIQUE(point_key, polygon_key), FOREIGN KEY(point_key) REFERENCES point_review(point_key), FOREIGN KEY(polygon_key) REFERENCES polygon_review(polygon_key)')
    db.execute("CREATE INDEX candidate_edges_polygon ON candidate_edges(polygon_key)")
    if len(edges)!=result["counts"]["candidate_edges"] or len(prow)!=result["counts"]["points_total"] or len(grow)!=result["counts"]["polygons_total"]:
        raise ValueError("Point audit table count does not close")
    _assert_zero(db,"SELECT COUNT(*) FROM point_review p WHERE p.candidate_count != (SELECT COUNT(*) FROM candidate_edges e WHERE e.point_key=p.point_key)","Point candidate count does not close")
    _assert_zero(db,"SELECT COUNT(*) FROM polygon_review p WHERE p.covering_point_count != (SELECT COUNT(*) FROM candidate_edges e WHERE e.polygon_key=p.polygon_key AND e.relation IN ('interior','boundary')) OR p.radius_candidate_point_count != (SELECT COUNT(*) FROM candidate_edges e WHERE e.polygon_key=p.polygon_key AND e.relation='within_radius')","Polygon candidate counts do not close")
    for status,col in (("interior_unique","interior_unique_count"),("boundary_unique","boundary_unique_count"),("multiple_candidates","multiple_candidates_count"),("nearest_candidate","nearest_candidate_count")):
        _assert_zero(db,f"SELECT COUNT(*) FROM polygon_review p WHERE p.{col} != (SELECT COUNT(*) FROM candidate_edges e WHERE e.polygon_key=p.polygon_key AND e.point_status='{status}')","Polygon reverse evidence counts do not close")
    _assert_zero(db,"SELECT COUNT(*) FROM polygon_review p WHERE p.nearest_competing_count != (SELECT COUNT(*) FROM candidate_edges e JOIN point_review q ON q.point_key=e.point_key WHERE e.polygon_key=p.polygon_key AND e.point_status='nearest_candidate' AND q.candidate_count>1)","Competing nearby reverse count does not close")
    return {"point_review":len(prow),"polygon_review":len(grow),"candidate_edges":len(edges),
            "point_review_null_geometry":pn,"polygon_review_null_geometry":gn,"null_geometry_rows":pn+gn}


def _area(db,result,notes,srs):
    m=result["metadata"];sha=result["sha256"];scrs=m["source_crs"];tcrs=m["target_crs"]
    sources=[];targets=[]
    for row in result["sources"]:
        values={**_identity(row,"source_key",scrs,sha),"coverage_status":row["coverage_status"],"source_value":float(row["value"]),
                "allocated_estimate":row["allocated"],"residual_total":row["residual"],"coverage_fraction":row["coverage_fraction"],
                "residual_fraction":row["residual_fraction"],"area_m2":row["area_m2"],"intersection_area_m2":row["intersection_area_m2"],
                "edge_count":row["edge_count"],"area_tolerance_m2":row["area_tolerance_m2"],"review_note":notes.get(row["source_key"],"")}
        sources.append((values,_native_geom(row,True,{"Polygon","MultiPolygon"})))
    for row in result["targets"]:
        status="no_coverage" if row["edge_count"]==0 else "full_coverage" if abs(row["intersection_area_m2"]-row["area_m2"])<=row["area_tolerance_m2"] else "partial_coverage"
        values={**_identity(row,"target_key",tcrs,sha),"coverage_status":status,"allocated_estimate":row["allocated"],
                "coverage_fraction":row["coverage_fraction"],"area_m2":row["area_m2"],"intersection_area_m2":row["intersection_area_m2"],
                "edge_count":row["edge_count"],"area_tolerance_m2":row["area_tolerance_m2"]}
        targets.append((values,_native_geom(row,True,{"Polygon","MultiPolygon"})))
    _feature_layer(db,"source_allocation","All source regions; uniform-area estimated allocation; residual preserved; native XY",srs[scrs],SOURCE_FIELDS,sources,"polygon")
    _feature_layer(db,"target_allocation","All targets; estimated allocation, not measured values; no_coverage distinct from zero under coverage; native XY",srs[tcrs],TARGET_FIELDS,targets,"polygon")
    edges=[{"source_key":r["source_key"],"target_key":r["target_key"],"intersection_area_m2":r["intersection_area_m2"],
            "weight":r["weight"],"allocation_estimate":r["allocation"],"audit_sha256":sha} for r in result["edges"]]
    outside=[{**r,"audit_sha256":sha} for r in result["outside_source_target_overlaps"]]
    _attributes(db,"allocation_edges","All positive-area source-target allocation edges; original area fractions, no renormalization",AREA_EDGES,edges,
                ', UNIQUE(source_key,target_key), FOREIGN KEY(source_key) REFERENCES source_allocation(source_key), FOREIGN KEY(target_key) REFERENCES target_allocation(target_key)')
    db.execute("CREATE INDEX allocation_edges_target ON allocation_edges(target_key)")
    _attributes(db,"outside_target_overlaps","Positive target overlap outside active source supports; does not allocate mass",OVERLAPS,outside,
                ', UNIQUE(target_key_a,target_key_b), FOREIGN KEY(target_key_a) REFERENCES target_allocation(target_key), FOREIGN KEY(target_key_b) REFERENCES target_allocation(target_key)')
    if len(edges)!=result["counts"]["edges"] or len(sources)!=result["counts"]["sources_total"] or len(targets)!=result["counts"]["targets_total"] or len(outside)!=result["counts"]["outside_source_target_overlap_pairs"]:
        raise ValueError("Area audit table counts do not close")
    _assert_zero(db,"SELECT COUNT(*) FROM source_allocation s WHERE s.edge_count != (SELECT COUNT(*) FROM allocation_edges e WHERE e.source_key=s.source_key)","Source allocation edge counts do not close")
    _assert_zero(db,"SELECT COUNT(*) FROM target_allocation t WHERE t.edge_count != (SELECT COUNT(*) FROM allocation_edges e WHERE e.target_key=t.target_key)","Target allocation edge counts do not close")
    return {"source_allocation":len(sources),"target_allocation":len(targets),"allocation_edges":len(edges),"outside_target_overlaps":len(outside),"null_geometry_rows":0}


def _summary_value(section,key,value,sha):
    typ="null";iv=rv=tv=None
    if type(value) is bool:typ="boolean";iv=int(value)
    elif type(value) is int:
        typ="integer"
        if -(2**63)<=value<2**63:iv=value
    elif type(value) is float:typ="real";rv=value
    elif isinstance(value,str):typ="text";tv=value
    elif isinstance(value,list):typ="array"
    elif isinstance(value,dict):typ="object"
    return {"section":section,"key":key,"value_type":typ,"value_json":_json(value),"integer_value":iv,
            "real_value":rv,"text_value":tv,"audit_sha256":sha}


def _metadata(db,mode,result,config,notes,counts):
    sha=result["sha256"]
    export={"mode":mode,"scope":"all","geometry_dimension":2,"geometry_coordinate_space":"native XY source CRS per layer",
            "invalid_geometry_policy":"SQL NULL; invalid original geometry omitted, diagnostic row retained",
            "source_properties_included":False,"reference_context_included":False,"review_notes_included":True,
            "review_note_count":len(notes),"source_fingerprints":"browser-normalized collection SHA256, not raw file bytes",
            "assumption":"candidate evidence only; no assignment" if mode=="point" else "uniform-area estimate; not observed target value; no renormalization",
            "standard":"OGC GeoPackage 1.3","attribute_storage":"typed source feature ID in JSON; original arbitrary properties omitted",
            "audit_sha256":sha,**counts}
    records=[]
    for section,values in (("metadata",result["metadata"]),("counts",result["counts"]),("totals",result.get("totals",{})),("config",config),("export",export)):
        records.extend(_summary_value(section,key,value,sha) for key,value in values.items())
    warnings=[*result["warnings"],"Native XY geometry only; Z/M and invalid original geometry are omitted. SQL NULL geometry preserves an invalid audit row.",
              "Only selected evidence columns and source IDs are exported. Source IDs, geometry, and your review notes may contain sensitive information; review before sharing.",
              "Reference context and arbitrary source properties are excluded. Audit SHA256 binds browser-normalized data/configuration; it is not a signature."]
    _attributes(db,"export_summary","Typed original audit counts, totals, parameters and delivery metadata",SUMMARY_FIELDS,records,', UNIQUE(section,key)')
    _attributes(db,"warnings","Original scientific limits and delivery/privacy caveats",WARNING_FIELDS,[{"warning":w,"audit_sha256":sha} for w in warnings])
    return {"export_summary":len(records),"warnings":len(warnings)}


def export_review_gpkg(value):
    """Stateless all-case delivery; verify current input, notes and exact audit SHA first."""
    _object(value,REQUEST_KEYS,"GeoPackage delivery request")
    mode=_mode(value["mode"]);payload=value["payload"];config=_payload(mode,payload)
    result=_checked_audit(mode,payload,value["audit_sha256"]);primary,_=_keys(mode,result);notes=_notes(value["review_notes"],primary)
    m=result["metadata"];texts=(m["point_crs"],m["polygon_crs"]) if mode=="point" else (m["source_crs"],m["target_crs"])
    # In-memory SQLite avoids leaving a raw spatial artifact in user temporary folders.
    db=sqlite3.connect(":memory:")
    try:
        db.execute("PRAGMA page_size=4096")
        db.execute(f"PRAGMA max_page_count={MAX_GPKG_BYTES//4096}")
        db.execute("PRAGMA foreign_keys=ON")
        _init_gpkg_schema(db)
        srs=_register_crs(db,texts)
        counts=_point(db,result,notes,srs) if mode=="point" else _area(db,result,notes,srs)
        counts.update(_metadata(db,mode,result,config,notes,counts))
        if db.execute("PRAGMA foreign_key_check").fetchall():raise ValueError("GeoPackage evidence relation closure failed")
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("GeoPackage SQLite integrity check failed")
        db.commit()
        raw=db.serialize()
        if len(raw)>MAX_GPKG_BYTES:raise ValueError("GeoPackage exceeds 64 MiB delivery limit; subset input data")
    except sqlite3.Error as exc:
        if getattr(exc,"sqlite_errorcode",None)==sqlite3.SQLITE_FULL:raise ValueError("GeoPackage exceeds 64 MiB delivery limit; subset input data") from exc
        raise
    finally:db.close()
    return {"encoding":"base64","data":base64.b64encode(raw).decode("ascii"),
            "filename":"point-review.gpkg" if mode=="point" else "area-allocation.gpkg","counts":counts}
