"""Portable, deterministic QGIS 3 project for the *existing* polygon delivery.

Only a presentation document; no QGIS installation or new geometry algorithm
needed on the Copilot server. Read exact schema/bounds from the emitted GPKG.
"""
from contextlib import closing
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from pyproj import CRS, Transformer

# Source is encoded by solid vs dashed outline; status by color/legend.
CATEGORIES = [
    ("investigation", "Needs investigation / 待调查", "181,38,38,255"),
    ("completed", "Review completed / 已完成复核", "23,115,91,255"),
    ("recorded", "Decision recorded / 已记录决定", "26,106,140,255"),
    ("excluded", "Excluded from review / 不再复核", "123,129,138,255"),
    ("unpaired", "No accepted candidate / 无合格候选", "214,91,0,255"),
    ("complex", "Complex candidate / 复杂候选", "123,57,172,255"),
    ("warning", "Geometry warning / 几何警示", "169,117,6,255"),
    ("pending", "Other pending / 其他待复核", "70,91,110,255"),
]
STYLE_EXPRESSION = """CASE
WHEN "review_state" = 'Needs investigation' THEN 'investigation'
WHEN "review_state" = 'Review completed' THEN 'completed'
WHEN "review_state" = 'Decision recorded' THEN 'recorded'
WHEN "review_state" = 'Excluded from further review' THEN 'excluded'
WHEN "relation" = 'no_candidate' THEN 'unpaired'
WHEN "relation" IN ('one_to_many','many_to_one','ambiguous_many_to_many') THEN 'complex'
WHEN coalesce("warnings",'') <> '' THEN 'warning'
ELSE 'pending' END"""
LAYERS = [
    ("comparison_review", "Comparison · dashed / 对比图层 · 虚线", "Polygon"),
    ("primary_review", "Primary · solid / 主图层 · 实线", "Polygon"),
    ("study_area_aoi", "Study area / 研究区域", "Polygon"),
    ("candidate_pairs", "Candidate relations / 候选关系", "NoGeometry"),
    ("export_summary", "Export scope & counts / 范围与统计", "NoGeometry"),
]
URI = "./gis/review-layers.gpkg|layername="

def tag(parent, element_name, text_value=None, **attrs):
    child = ET.SubElement(parent, element_name, {k: str(v) for k,v in attrs.items()})
    if text_value is not None:
        child.text = str(text_value)
    return child

def crs_xml(parent, name, crs):
    s = tag(tag(parent,name),"spatialrefsys",nativeFormat="Wkt")
    tag(s,"wkt",crs.to_wkt())
    authority=crs.to_authority()
    if authority:
        tag(s,"authid",":".join(authority))
        if authority[0]=="EPSG":tag(s,"srid",authority[1])
    tag(s,"description",crs.name)
    tag(s,"geographicflag",str(crs.is_geographic).lower())

def style(parent, table):
    is_aoi=table=="study_area_aoi"
    categories=CATEGORIES if not is_aoi else [("", "Study area", "45,105,155,255")]
    attrs={"type":"singleSymbol" if is_aoi else "categorizedSymbol","symbollevels":"0"}
    if not is_aoi: attrs["attr"]=STYLE_EXPRESSION
    r=tag(parent,"renderer-v2",**attrs)
    if not is_aoi:
        c=tag(r,"categories")
        for i,(key,label,_) in enumerate(categories):
            tag(c,"category",label=label,value=key,render="true",type="string",symbol=i)
    symbols=tag(r,"symbols")
    for i,(_,_,color) in enumerate(categories):
        sym=tag(symbols,"symbol",name=i,type="fill",alpha="1",clip_to_extent="1")
        layer=tag(sym,"layer",**{"class":"SimpleFill","enabled":"1","pass":"0","locked":"0"})
        opts=tag(layer,"Option",type="Map")
        for key,value in {
            "color":"0,0,0,0","style":"no","outline_color":color,
            "outline_style":"solid" if table=="primary_review" else "dash",
            "outline_width":"0.32" if table=="primary_review" else "0.72",
            "outline_width_unit":"MM","joinstyle":"round",
        }.items():tag(opts,"Option",name=key,value=value,type="QString")

def portable_qgis_project(gpkg, snapshot, counts):
    """Reuse exact GPKG bytes; never copy raw source layers or external links."""
    with TemporaryDirectory(prefix="qgis-project-") as tmp:
        path=Path(tmp)/"scope.gpkg";path.write_bytes(gpkg)
        with closing(sqlite3.connect(path)) as db:
            rows={r[0]:r[1:] for r in db.execute(
                "SELECT c.table_name,c.min_x,c.min_y,c.max_x,c.max_y,s.definition "
                "FROM gpkg_contents c LEFT JOIN gpkg_spatial_ref_sys s USING(srs_id)")}
            fields={table:[c[1] for c in db.execute(f'PRAGMA table_info("{table}")') if c[1]!="geom"] for table,_,_ in LAYERS if table in rows}
    root=ET.Element("qgis",version="3.40.6-Bratislava",projectname="Copilot review / 空间复核")
    tag(root,"title","Copilot review / 空间复核")
    project_crs=CRS.from_epsg(4326)  # display only; original layer CRS and analysis CRS unchanged
    crs_xml(root,"projectCrs",project_crs)
    tree=tag(root,"layer-tree-group")
    layers=tag(root,"projectlayers")
    bounds=[];ids={}
    for table,label,geom in LAYERS:
        if table not in rows:continue
        xmin,ymin,xmax,ymax,wkt=rows[table]
        layer_id="copilot_"+table;ids[table]=layer_id
        tag(tree,"layer-tree-layer",id=layer_id,name=label,source=URI+table,providerKey="ogr",
            checked="Qt::Checked" if geom!="NoGeometry" else "Qt::Unchecked",expanded="1" if geom!="NoGeometry" else "0")
        layer=tag(layers,"maplayer",type="vector",geometry=geom,readOnly="1",labelsEnabled="0")
        tag(layer,"id",layer_id);tag(layer,"datasource",URI+table);tag(layer,"layername",label);tag(layer,"provider","ogr",encoding="UTF-8")
        if geom!="NoGeometry":
            source_crs=CRS.from_wkt(wkt);crs_xml(layer,"srs",source_crs)
            if xmin is not None:
                box=Transformer.from_crs(source_crs,project_crs,always_xy=True).transform_bounds(xmin,ymin,xmax,ymax,densify_pts=21)
                if all(math.isfinite(x) for x in box) and box[1]<=box[3]:
                    bounds.append(box if box[0]<=box[2] else (-180,box[1],180,box[3]))
            style(layer,table)
        if table in ("primary_review","comparison_review"):
            tag(layer,"previewExpression",'"case_id" || \' | \' || "native_source_id"')
        priority = ["case_id","native_source_id","review_state","review_note","relation","warnings","feature_uid"] if table in ("primary_review","comparison_review") else (["primary_case_id","comparison_case_id","threshold_accepted","iou","primary_feature_uid","comparison_feature_uid"] if table=="candidate_pairs" else [])
        ordered=[f for f in priority if f in fields[table]]+[f for f in fields[table] if f not in priority]
        columns=tag(tag(layer,"attributetableconfig",sortOrder="0",sortExpression="",actionWidgetStyle="dropDown"),"columns")
        for field in ordered:
            tag(columns,"column",type="field",name=field,hidden="0",width="280" if field=="review_note" else "-1")
        meta=tag(layer,"resourceMetadata")
        tag(meta,"title",label);tag(meta,"abstract",
            "Read-only delivery copy. GIS scope: "+str(counts["export_scope"])+
            ". Stable case_id and feature_uid connect to evidence.json; candidate relations are not verified identity. "
            "Full notes/history and attribute facts: see project.json, evidence.json and report.md beside this project.")
    # Native QGIS related-record links use existing closed foreign keys, no new rows.
    relations=tag(root,"relations")
    for role in ("primary","comparison"):
        rel=tag(relations,"relation",id="copilot_"+role+"_pairs",name=role.title()+" candidate pairs",
                referencingLayer=ids["candidate_pairs"],referencedLayer=ids[role+"_review"],strength="Association")
        tag(rel,"fieldRef",referencingField=role+"_feature_uid",referencedField="feature_uid")
    if bounds:
        x0=min(b[0] for b in bounds);y0=min(b[1] for b in bounds);x1=max(b[2] for b in bounds);y1=max(b[3] for b in bounds)
        margin=max(x1-x0,y1-y0)*.06 or .001
        view=tag(root,"ProjectViewSettings",UseProjectScales="0",rotation="0")
        extent=tag(view,"DefaultViewExtent",xmin=repr(x0-margin),ymin=repr(y0-margin),xmax=repr(x1+margin),ymax=repr(y1+margin))
        holder=tag(extent,"crs");crs_xml(holder,"srs",project_crs)
        extent.append(holder.find("srs/spatialrefsys"));extent.remove(holder)
    properties=tag(root,"properties");tag(tag(properties,"Paths"),"Absolute","false",type="bool")
    tag(tag(properties,"SpatialRefSys"),"ProjectionsEnabled","1",type="int")
    meta=tag(root,"projectMetadata");tag(meta,"title","Copilot review / 空间复核")
    tag(meta,"abstract",
        f"GIS export: {counts['export_scope']}; {counts['cases']} cases. Snapshot SHA-256: {snapshot['sha256']}. "
        "Only GIS layers follow selected scope; evidence.json, report.md and project.json cover all cases and reviews. "
        "See manifest.json for file hashes and README.txt for data/scope/privacy boundaries. "
        "Style colors are review state / geometry cues, not accuracy or identity confidence. "
        "Attribute conflicts require the full evidence; do not infer them from map colors.")
    return b"<?xml version='1.0' encoding='UTF-8'?>\n"+ET.tostring(root,encoding="utf-8")
