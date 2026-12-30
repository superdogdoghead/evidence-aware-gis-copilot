"""Independent actual QGIS 3.40 validation of browser-downloaded portable ZIPs.
Run with system QGIS Python, not the Copilot environment. No private inputs.
"""
import argparse,hashlib,json,math,os,shutil,sqlite3,sys,zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from qgis.core import (QgsApplication,QgsProject,QgsVectorLayer,QgsExpression,QgsExpressionContext,
    QgsExpressionContextUtils,Qgis,QgsCoordinateTransform,QgsMapSettings,QgsMapRendererParallelJob)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def category(f):
    state=f["review_state"]
    states={"Review completed":"completed","Needs investigation":"investigation","Decision recorded":"recorded","Excluded from further review":"excluded"}
    if state in states:return states[state]
    if f["relation"]=="no_candidate":return "unpaired"
    if f["relation"] in ("one_to_many","many_to_one","ambiguous_many_to_many"):return "complex"
    if f["warnings"]:return "warning"
    return "pending"

def check(bundle,dest,render):
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(bundle) as z:
        manifest=json.loads(z.read("manifest.json"))
        for name,info in manifest["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest()==info["sha256"]
        assert set(z.namelist())==set(manifest["files"])|{"manifest.json"}
        z.extractall(dest)
    assert not manifest["original_source_file_bytes_included"]
    old=dest;dest=dest.with_name(dest.name+" 移动");shutil.move(old,dest);assert not old.exists()
    xml=ET.parse(dest/"review.qgs").getroot()
    assert all(n.text.startswith("./gis/review-layers.gpkg|layername=") for n in xml.findall("projectlayers/maplayer/datasource"))
    assert not any(n.text and ("://" in n.text or n.text.startswith("/")) for n in xml.findall(".//datasource"))
    gpkg=dest/"gis/review-layers.gpkg";expected_hash=sha(gpkg)
    data=json.loads((dest/"project.json").read_text())
    evidence=json.loads((dest/"evidence.json").read_text())
    assert evidence["snapshot"]==data["snapshot"] and manifest["snapshot_sha256"]==data["snapshot"]["sha256"]
    counts=manifest["gis_counts"];case_ids=set();review_notes=0;cats={}
    with sqlite3.connect(gpkg) as db:
        expected={t:db.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for (t,) in db.execute("SELECT table_name FROM gpkg_contents")}
        rows={role:{tuple(r) for r in db.execute(f'SELECT feature_uid,case_id,native_source_id,review_state,review_note FROM {role}_review')} for role in ("primary","comparison")}
        edges={tuple(r) for r in db.execute("SELECT primary_feature_uid,comparison_feature_uid,primary_case_id,comparison_case_id FROM candidate_pairs")}
    assert len({a for a,*_ in rows["primary"]})==len(rows["primary"])
    for a,b,ca,cb in edges:
        assert any(r[0]==a and r[1]==ca for r in rows["primary"])
        assert any(r[0]==b and r[1]==cb for r in rows["comparison"])
    for pass_num in (1,2):
        project=QgsProject.instance();project.clear()
        assert project.read(str(dest/"review.qgs")) and project.crs().authid()=="EPSG:4326"
        loaded={l.source().split("|layername=")[-1]:l for l in project.mapLayers().values()}
        assert set(loaded)==set(expected)
        rect=project.viewSettings().defaultViewExtent()
        assert project.metadata().abstract().find(manifest["snapshot_sha256"])>=0
        assert project.metadata().abstract().find("evidence.json")>=0
        for table,l in loaded.items():
            assert l.isValid() and l.featureCount()==expected[table] and l.readOnly(),table
            assert Path(l.source().split("|")[0]).resolve()==gpkg.resolve()
            if table not in ("primary_review","comparison_review","study_area_aoi"):continue
            assert l.crs().isValid()
            if l.featureCount():
                assert rect.crs()==project.crs() and not rect.isEmpty()
                tx=QgsCoordinateTransform(l.crs(),project.crs(),project)
                ex=tx.transformBoundingBox(l.extent())
                assert rect.contains(ex), (rect,ex)
            if table=="study_area_aoi":
                assert l.renderer().type()=="singleSymbol";continue
            role=table.split("_")[0];renderer=l.renderer()
            columns=l.attributeTableConfig().columns()
            assert [col.name for col in columns[:4]]==["case_id","native_source_id","review_state","review_note"]
            assert renderer.type()=="categorizedSymbol" and len(renderer.categories())==8
            for cat in renderer.categories():
                props=cat.symbol().symbolLayer(0).properties()
                assert props["outline_style"]==("solid" if role=="primary" else "dash")
                assert cat.label() and props["outline_color"]!="0,0,0,0"
            actual=set()
            ctx=QgsExpressionContext();ctx.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(l))
            ex=QgsExpression(renderer.classAttribute());assert not ex.hasParserError() and ex.prepare(ctx)
            for f in l.getFeatures():
                row=tuple(f[k] for k in ("feature_uid","case_id","native_source_id","review_state","review_note"))
                actual.add(row);case_ids.add(row[1]);ctx.setFeature(f)
                key=ex.evaluate(ctx);assert not ex.hasEvalError() and key==category(f),(key,category(f))
                if pass_num==1:
                    cats[key]=cats.get(key,0)+1
                    if row[4]:
                        assert data["reviews"][row[1]]["note"]==row[4];review_notes+=1
                assert not f.geometry().isEmpty() and f.geometry().isGeosValid()
            assert actual==rows[role]
        assert len(case_ids)==counts["cases"]
        relations=project.relationManager().relations()
        assert len(relations)==2 and all(r.isValid() for r in relations.values())
        for role in ("primary","comparison"):
            r=relations["copilot_"+role+"_pairs"]
            side=r.referencedLayer()
            for f in side.getFeatures():
                seen={tuple(e[k] for k in ("primary_feature_uid","comparison_feature_uid","primary_case_id","comparison_case_id")) for e in r.getRelatedFeatures(f)}
                assert seen=={e for e in edges if e[0 if role=="primary" else 1]==f["feature_uid"]}
        if pass_num==1 and not rect.isEmpty() and counts["cases"] and render:
            settings=QgsMapSettings();settings.setLayers([n.layer() for n in project.layerTreeRoot().findLayers() if n.layer().isSpatial()])
            settings.setDestinationCrs(project.crs());settings.setExtent(rect);settings.setOutputSize(QSize(1100,650));settings.setBackgroundColor(QColor("#f8fafc"))
            job=QgsMapRendererParallelJob(settings);job.start();job.waitForFinished()
            image=job.renderedImage();assert not image.isNull() and image.save(str(render))
        project.clear()
    assert sha(gpkg)==expected_hash
    return dict(bundle=bundle.name,scope=counts["export_scope"],layers=expected,case_count=len(case_ids),all_evidence_cases=len(data["snapshot"]["result"]["cases"]),notes=review_notes,categories=cats,relations=2,portable_reopen=2,gpkg_unchanged=True,manifest_verified=True)
def main():
    parser=argparse.ArgumentParser();parser.add_argument("out",type=Path);parser.add_argument("bundles",nargs="+",type=Path);args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    app=QgsApplication([],False);app.initQgis()
    output=[]
    for i,bundle in enumerate(args.bundles):
        output.append(check(bundle,args.out/f"交付 测试 {i}",args.out/f"qgis-map-{i}.png"))
    report={"QGIS":Qgis.QGIS_VERSION, "checks":output}
    (args.out/"qgis-reference.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
