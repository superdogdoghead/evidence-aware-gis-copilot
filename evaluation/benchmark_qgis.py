import csv, json, hashlib, time, sys, os, math
from pathlib import Path
from collections import Counter,defaultdict
from qgis.core import *
from qgis.PyQt.QtCore import QVariant
sys.path.append('/usr/share/qgis/python/plugins')
from processing.core.Processing import Processing
import processing
app=QgsApplication([],False); app.initQgis(); Processing.initialize()
source=Path(sys.argv[1]); out=Path(sys.argv[2]); out.mkdir(exist_ok=True,parents=True)
files=['osm-tagged-points.geojson','nyc-primary.geojson','census-tracts.geojson','voting-districts.geojson']
sha={f:hashlib.sha256((source/f).read_bytes()).hexdigest() for f in files}
def load(name,role,typ,field=None):
 doc=json.loads((source/name).read_text()); features=QgsJsonUtils.stringToFeatureList(json.dumps(doc))
 assert len(features)==len(doc['features'])
 return layer(role,typ,[(f.geometry(),{role+'_key':f'{role}-{i+1:06d}','source_id_json':json.dumps(raw.get('id'),ensure_ascii=False),**({'POP100':raw['properties'][field]} if field else {})}) for i,(f,raw) in enumerate(zip(features,doc['features']))])
def layer(name,typ,records,crs=None):
 l=QgsVectorLayer(typ+('?crs=EPSG:4326' if typ!='None' else ''),name,'memory'); dp=l.dataProvider()
 if crs: l.setCrs(crs)
 if records:
  allfields={k for _,d in records for k in d}; names=sorted(allfields)
  fs=[]
  for k in names:
   sample=next((d[k] for _,d in records if d.get(k) is not None),None)
   fs.append(QgsField(k,QVariant.Double if isinstance(sample,(int,float)) else QVariant.String))
  dp.addAttributes(fs);l.updateFields()
  feats=[]
  for g,d in records:
   f=QgsFeature(l.fields());f.setAttributes([d.get(k) for k in names])
   if g is not None:f.setGeometry(g)
   feats.append(f)
  assert dp.addFeatures(feats)[0]
 l.updateExtents();return l
def runalg(name,params):
 params['OUTPUT']='memory:'; return processing.run(name,params)['OUTPUT']
def save(l,path,name,first):
 opt=QgsVectorFileWriter.SaveVectorOptions();opt.driverName='GPKG';opt.layerName=name
 if not first:opt.actionOnExistingFile=QgsVectorFileWriter.CreateOrOverwriteLayer
 ret=QgsVectorFileWriter.writeAsVectorFormatV3(l,str(path),QgsCoordinateTransformContext(),opt)
 assert ret[0]==QgsVectorFileWriter.NoError,ret
 result=QgsVectorLayer(str(path)+'|layername='+name,name,'ogr');assert result.isValid() and result.featureCount()==l.featureCount()
 return result
def crs_local(layers,proj):
 b=QgsRectangle(layers[0].extent())
 for l in layers[1:]:b.combineExtentWith(l.extent())
 center=b.center();spec=f'+proj={proj} +lat_0={center.y():.12f} +lon_0={center.x():.12f} +datum=WGS84 +units=m +no_defs +type=crs'
 c=QgsCoordinateReferenceSystem.fromProj(spec);assert c.isValid();return c,spec
def attrs(f):return {n:f[n] for n in f.fields().names()}
def rows(l):return list(l.getFeatures())
def csvout(path,rs):
 if not rs:return
 with path.open('w',newline='',encoding='utf8') as fp:
  w=csv.DictWriter(fp,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
def delivery(folder,layers):
 path=folder/'evidence.gpkg';proj=QgsProject()
 result=[]
 for i,(name,l) in enumerate(layers):
  r=save(l,path,name,i==0);proj.addMapLayer(r);result.append(r)
 project=folder/'evidence.qgz';assert proj.write(str(project));expected={l.name():l.featureCount() for l in result}
 reopened=QgsProject();assert reopened.read(str(project));assert {l.name():l.featureCount() for l in reopened.mapLayers().values()}==expected
 notes=[f['review_note'] for l in reopened.mapLayers().values() if 'review_note' in l.fields().names() for f in l.getFeatures() if f['review_note']== 'Benchmark review note']
 assert len(notes)==1
 return expected
def point_task(folder):
 p=load(files[0],'point','Point');g=load(files[1],'polygon','MultiPolygon')
 assert p.featureCount()==102 and g.featureCount()==39
 pg={f['point_key']:f for f in rows(p)};gg={f['polygon_key']:f for f in rows(g)}
 # Native QGIS Processing one-to-many join, no excluded unmatched
 joined=runalg('native:joinattributesbylocation',{'INPUT':p,'JOIN':g,'PREDICATE':[0],'JOIN_FIELDS':['polygon_key'],'METHOD':0,'DISCARD_NONMATCHING':False,'PREFIX':'j_'})
 edges=[];by=defaultdict(list)
 for r in rows(joined):
  pk=r['point_key'];gk=r['j_polygon_key']
  if QgsVariantUtils.isNull(gk):continue
  kind='interior' if gg[gk].geometry().contains(pg[pk].geometry()) else 'boundary'
  by[pk].append(gk);edges.append(dict(point_key=pk,polygon_key=gk,relation=kind,distance_m=0.0))
 statuses={k:'no_candidate' if not by[k] else 'multiple_candidates' if len(by[k])>1 else next(e['relation']+'_unique' for e in edges if e['point_key']==k) for k in pg}
 assert len(edges)==47 and Counter(statuses.values())=={'interior_unique':47,'no_candidate':55}
 # Optional 25 m candidate search in same local AEQD. Native QGIS spatial join
 # yields direct candidates; distance uses native QgsGeometry after native reproject.
 crs,spec=crs_local([p,g],'aeqd');pp=runalg('native:reprojectlayer',{'INPUT':p,'TARGET_CRS':crs});gp=runalg('native:reprojectlayer',{'INPUT':g,'TARGET_CRS':crs})
 extra=[]
 for f in rows(pp):
  if by[f['point_key']]:continue
  for h in rows(gp):
   d=f.geometry().distance(h.geometry())
   if d<=25:extra.append(dict(point_key=f['point_key'],polygon_key=h['polygon_key'],relation='within_radius',distance_m=d))
 assert len(extra)==33
 csvout(folder/'point-candidates.csv',edges);csvout(folder/'point-radius25.csv',edges+extra)
 pl=layer('point_review','Point',[(f.geometry(),{**attrs(f),'status':statuses[k],'review_note':'Benchmark review note' if k=='point-000002' else ''}) for k,f in pg.items()])
 # Same source polygons and stable IDs; edge table is relationships, not assignment.
 gl=layer('polygon_review','MultiPolygon',[(f.geometry(),attrs(f)) for f in gg.values()])
 el=layer('candidate_edges','None',[(None,e) for e in edges])
 saved=delivery(folder,[('point_review',pl),('polygon_review',gl),('candidate_edges',el)])
 return {'points':102,'polygons':39,'states':dict(Counter(statuses.values())),'edges':len(edges),'radius25_edges':len(edges)+len(extra),'radius25_points':len(set(e['point_key'] for e in extra)), 'aeqd':spec,'delivery':saved,'project_reopen_note_verified':True}
def area_task(folder):
 s=load(files[2],'source','MultiPolygon','POP100');t=load(files[3],'target','MultiPolygon')
 assert s.featureCount()==2 and t.featureCount()==4
 crs,spec=crs_local([s,t],'laea')
 sp=runalg('native:reprojectlayer',{'INPUT':s,'TARGET_CRS':crs});tp=runalg('native:reprojectlayer',{'INPUT':t,'TARGET_CRS':crs})
 sg={f['source_key']:f for f in rows(sp)};tg={f['target_key']:f for f in rows(tp)}
 joined=runalg('native:intersection',{'INPUT':sp,'OVERLAY':tp,'INPUT_FIELDS':['source_key','POP100'],'OVERLAY_FIELDS':['target_key']})
 edges=[];alloc=defaultdict(float);target=defaultdict(float)
 for f in rows(joined):
  a=f.geometry().area()
  if a<=0:continue
  sk,tk=f['source_key'],f['target_key'];weight=a/sg[sk].geometry().area();est=weight*f['POP100']
  edges.append(dict(source_key=sk,target_key=tk,intersection_area_m2=a,weight=weight,allocation_estimate=est));alloc[sk]+=est;target[tk]+=est
 assert len(edges)==7
 totals=sum(f['POP100'] for f in sg.values());est=sum(alloc.values());residual=sum(f['POP100']-alloc[k] for k,f in sg.items())
 assert abs(totals-est-residual)<1e-8 and totals==8415
 # Write native source geometry with calculated model results, not measured target values.
 sl=layer('source_allocation','MultiPolygon',[(f.geometry(),{**attrs(f),'allocated_estimate':alloc[f['source_key']],'residual_total':f['POP100']-alloc[f['source_key']],'review_note':'Benchmark review note' if f['source_key']=='source-000001' else ''}) for f in rows(s)])
 tl=layer('target_allocation','MultiPolygon',[(f.geometry(),{**attrs(f),'allocated_estimate':target[f['target_key']]}) for f in rows(t)])
 el=layer('allocation_edges','None',[(None,e) for e in edges])
 csvout(folder/'allocation-edges.csv',edges)
 saved=delivery(folder,[('source_allocation',sl),('target_allocation',tl),('allocation_edges',el)])
 return {'sources':2,'targets':4,'edges':len(edges),'source_total':totals,'allocated_estimate':est,'residual_total':residual,'conservation_error':totals-est-residual,'laea':spec,'delivery':saved,'project_reopen_note_verified':True}
report={'qgis':Qgis.QGIS_VERSION,'source_sha256':sha,'runs':[],'scope':'Actual QGIS native Processing engine with scripted steps, not GUI human timing; cloud hardware different. No ground truth claim.'}
for i in range(3):
 run={}
 for title,fn in [('point',point_task),('area',area_task)]:
  folder=out/f'run-{i+1}-{title}';folder.mkdir(exist_ok=False)
  start=time.perf_counter();r=fn(folder);r['elapsed_seconds']=time.perf_counter()-start;run[title]=r
 report['runs'].append(run)
(out/'qgis-benchmark-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
print(json.dumps(report,indent=2))
# Avoid Python QGIS object lifetime teardown crash after results are durable.
sys.stdout.flush();os._exit(0)
