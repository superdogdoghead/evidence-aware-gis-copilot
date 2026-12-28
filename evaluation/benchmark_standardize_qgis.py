import sys,json,csv,os
from pathlib import Path
from collections import defaultdict,Counter
from qgis.core import *
app=QgsApplication([],False);app.initQgis()
r=Path(sys.argv[1]);report=json.loads((r/'qgis-benchmark-report.json').read_text())
p=r/'run-1-point';a=r/'run-1-area'
def read(folder,name):
 l=QgsVectorLayer(str(folder/'evidence.gpkg')+'|layername='+name,name,'ogr')
 assert l.isValid()
 return [(f.geometry(),{k:f[k] for k in f.fields().names()}) for f in l.getFeatures()]
def edges(path,number):
 rs=list(csv.DictReader(path.open()))
 for x in rs:
  for k in number:x[k]=float(x[k])
 return rs
pts=read(p,'point_review');polys=read(p,'polygon_review')
def point_mode(path):
 es=edges(path,['distance_m']);by=defaultdict(list)
 for e in es:by[e['point_key']].append(e)
 ps=[]
 for _,f in pts:
  g=by[f['point_key']]
  status='no_candidate' if not g else 'nearest_candidate' if all(x['relation']=='within_radius' for x in g) else 'multiple_candidates' if len(g)>1 else g[0]['relation']+'_unique'
  ps.append(dict(point_key=f['point_key'],source_id_json=f['source_id_json'],status=status,candidate_count=len(g)))
 return dict(points=ps,polygons=[{k:f[k] for k in ['polygon_key','source_id_json']} for _,f in polys],edges=es)
src=read(a,'source_allocation');tgt=read(a,'target_allocation')
ae=edges(a/'allocation-edges.csv',['intersection_area_m2','weight','allocation_estimate'])
crs=QgsCoordinateReferenceSystem.fromProj(report['runs'][0]['area']['laea'])
tr=QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),crs,QgsProject.instance())
def area(g):
 g=QgsGeometry(g);g.transform(tr);return g.area()
def groups(key):
 d=defaultdict(list)
 for e in ae:d[e[key]].append(e)
 return d
sg=groups('source_key');tg=groups('target_key')
ss=[]
for g,f in src:
 v=f['POP100'];ag=area(g);k=f['source_key'];eg=sg[k]
 ss.append(dict(source_key=k,source_id_json=f['source_id_json'],source_value=v,area_m2=ag,allocated_estimate=f['allocated_estimate'],residual_total=f['residual_total'],coverage_fraction=sum(e['intersection_area_m2'] for e in eg)/ag))
tt=[]
for g,f in tgt:
 ag=area(g);k=f['target_key'];eg=tg[k]
 tt.append(dict(target_key=k,source_id_json=f['source_id_json'],allocated_estimate=f['allocated_estimate'],coverage_fraction=sum(e['intersection_area_m2'] for e in eg)/ag,edge_count=len(eg)))
out=dict(point0=point_mode(p/'point-candidates.csv'),point25=point_mode(p/'point-radius25.csv'),area=dict(source=ss,target=tt,edges=ae))
(r/'qgis-standardized-result.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print({k:{kk:len(vv) for kk,vv in v.items()} for k,v in out.items()})
sys.stdout.flush();os._exit(0)
