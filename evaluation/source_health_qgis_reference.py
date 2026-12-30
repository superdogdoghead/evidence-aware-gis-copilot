"""Independent QGIS provider check of real geometries and native WGS84 extents.

Run with QGIS Python, QT_QPA_PLATFORM=offscreen; no data uploaded.
QGIS may infer provider fields; only geometry counts/extent are compared here.
"""
import json,sys,math
from pathlib import Path
from qgis.core import QgsApplication,QgsVectorLayer,Qgis

QgsApplication.setPrefixPath("/usr",True)
app=QgsApplication([],False)
app.initQgis()
result=[]
for name in sys.argv[2:]:
    p=Path(name).resolve();layer=QgsVectorLayer(str(p),"reference","ogr")
    if not layer.isValid():raise ValueError("QGIS failed to open source")
    bounds=[];invalid=0
    for f in layer.getFeatures():
        g=f.geometry()
        if g.isNull() or g.isEmpty() or not g.isGeosValid():invalid+=1;continue
        r=g.boundingBox();bounds.append((r.xMinimum(),r.yMinimum(),r.xMaximum(),r.yMaximum()))
    v=dict(name=p.name,features=layer.featureCount(),valid=len(bounds),invalid=invalid,
           crs=layer.crs().authid(),bounds=[min(a[0] for a in bounds),min(a[1] for a in bounds),max(a[2] for a in bounds),max(a[3] for a in bounds)])
    result.append(v);del layer
report={"qgis":Qgis.QGIS_VERSION,"layers":result}
Path(sys.argv[1]).write_text(json.dumps(report,indent=2));print(json.dumps(report))
# Avoid QgsApplication teardown issues from provider-owned C++ objects.
