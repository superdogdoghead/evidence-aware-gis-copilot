import os,sys,json,hashlib,copy
from pathlib import Path
from collections import Counter,defaultdict
sys.path.append('/usr/share/qgis/python/plugins')
from qgis.core import *
from qgis.PyQt.QtCore import QVariant
from processing.core.Processing import Processing
import processing
app=QgsApplication([],False); app.initQgis(); Processing.initialize()
source=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();mode=sys.argv[3]
out.mkdir(parents=True,exist_ok=True)
names=['osm-tagged-points.geojson','nyc-primary.geojson']
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
raw_hashes={name:sha(source/name) for name in names}
def load(name,role,typ):
 d=json.loads((source/name).read_text()); fs=QgsJsonUtils.stringToFeatureList(json.dumps(d));l=QgsVectorLayer(typ+'?crs=EPSG:4326',role,'memory'); dp=l.dataProvider();dp.addAttributes([QgsField(role+'_key',QVariant.String),QgsField('source_id_json',QVariant.String)]);l.updateFields()
 features=[]
 for i,(f,raw) in enumerate(zip(fs,d['features']),1):
  x=QgsFeature(l.fields());x.setGeometry(f.geometry());x.setAttributes([f'{role}-{i:06d}',json.dumps(raw.get('id'),ensure_ascii=False)]);features.append(x)
 assert dp.addFeatures(features)[0];l.updateExtents();assert l.featureCount()==len(d['features'])==len(fs);return l
def param(model,p):
 m=QgsProcessingModelParameter();m.setParameterName(p.name());model.addModelParameter(p,m)
def child(model,id,alg,sources,output=None):
 c=QgsProcessingModelChildAlgorithm();c.setChildId(id);assert c.setAlgorithmId(alg);c.setActive(True)
 for k,v in sources.items():c.addParameterSources(k,[v])
 if output:
  o=QgsProcessingModelOutput(output,output);o.setChildId(id);o.setChildOutputName('OUTPUT');o.setMandatory(True);c.setModelOutputs({output:o})
 assert model.addChildAlgorithm(c)==id
def make_model(path):
 model=QgsProcessingModelAlgorithm();model.setName('point_review_candidates');model.setDisplayName('Point review candidates') if hasattr(model,'setDisplayName') else None
 param(model,QgsProcessingParameterFeatureSource('POINTS','Points',[QgsProcessing.TypeVectorPoint]));param(model,QgsProcessingParameterFeatureSource('POLYGONS','Polygons',[QgsProcessing.TypeVectorPolygon]));param(model,QgsProcessingParameterCrs('LOCAL_CRS','Local metric CRS'));param(model,QgsProcessingParameterNumber('RADIUS','Candidate radius (m)',QgsProcessingParameterNumber.Double,0,False,0,50000))
 p=QgsProcessingModelChildParameterSource.fromModelParameter;s=QgsProcessingModelChildParameterSource.fromStaticValue;o=QgsProcessingModelChildParameterSource.fromChildOutput
 child(model,'direct','native:joinattributesbylocation',{'INPUT':p('POINTS'),'JOIN':p('POLYGONS'),'PREDICATE':s([0]),'JOIN_FIELDS':s(['polygon_key']),'METHOD':s(0),'DISCARD_NONMATCHING':s(False),'PREFIX':s('j_')},'DIRECT')
 child(model,'points_m','native:reprojectlayer',{'INPUT':p('POINTS'),'TARGET_CRS':p('LOCAL_CRS')})
 child(model,'polys_m','native:reprojectlayer',{'INPUT':p('POLYGONS'),'TARGET_CRS':p('LOCAL_CRS')})
 child(model,'near','native:joinbynearest',{'INPUT':o('points_m','OUTPUT'),'INPUT_2':o('polys_m','OUTPUT'),'FIELDS_TO_COPY':s(['polygon_key']),'DISCARD_NONMATCHING':s(False),'PREFIX':s('j_'),'NEIGHBORS':s(39),'MAX_DISTANCE':p('RADIUS')},'NEAR')
 model.updateDestinationParameters();print('model parameters',[x.name() for x in model.parameterDefinitions()]);assert model.toFile(str(path))
 return model
def review_layer(p,status,note):
 l=QgsVectorLayer('Point?crs=EPSG:4326','review','memory'); dp=l.dataProvider();dp.addAttributes([QgsField('point_key',QVariant.String),QgsField('status',QVariant.String),QgsField('review_note',QVariant.String)]);l.updateFields()
 fs=[]
 for f in p.getFeatures():
  key=f['point_key'];x=QgsFeature(l.fields());x.setGeometry(f.geometry());x.setAttributes([key,status[key],note if key=='point-000001' else '']);fs.append(x)
 assert dp.addFeatures(fs)[0];l.updateExtents();return l
def save_layer(layer,path,name,first):
 opt=QgsVectorFileWriter.SaveVectorOptions();opt.driverName='GPKG';opt.layerName=name
 if not first:opt.actionOnExistingFile=QgsVectorFileWriter.CreateOrOverwriteLayer
 ret=QgsVectorFileWriter.writeAsVectorFormatV3(layer,str(path),QgsCoordinateTransformContext(),opt);assert ret[0]==QgsVectorFileWriter.NoError,ret
 result=QgsVectorLayer(str(path)+'|layername='+name,name,'ogr');assert result.isValid() and result.featureCount()==102
 return result
def load_manifest():
 data=json.loads((out/'handoff.json').read_text());assert data['source_sha256']==raw_hashes,'Original byte SHA mismatch';assert data['qgis']==Qgis.QGIS_VERSION
 assert data['model_sha256']==sha(out/'point_review.model3');return data
recorded=load_manifest() if mode=='review' else None
p=load(names[0],'point','Point');g=load(names[1],'polygon','MultiPolygon')
assert p.featureCount()==102 and g.featureCount()==39
b=QgsRectangle(p.extent());b.combineExtentWith(g.extent());center=b.center();spec=f'+proj=aeqd +lat_0={center.y():.12f} +lon_0={center.x():.12f} +datum=WGS84 +units=m +no_defs +type=crs'
if recorded:assert spec==recorded['local_crs']
crs=QgsCoordinateReferenceSystem.fromProj(spec);assert crs.isValid()
if mode=='author':make_model(out/'point_review.model3')
model=QgsProcessingModelAlgorithm();assert model.fromFile(str(out/'point_review.model3'));model.setSourceFilePath(str(out/'point_review.model3'))
print('reloaded outputs',[x.name() for x in model.destinationParameterDefinitions()])
p_map={f['point_key']:f for f in p.getFeatures()};g_map={f['polygon_key']:f for f in g.getFeatures()}
notes=[r['note'] for r in recorded['runs']] if recorded else ['0 m: no candidate does not prove absence.','25 m: nearby candidate requires verification.'];radii=[r['radius_m'] for r in recorded['runs']] if recorded else [0,25];runs=[];states=[]
project=QgsProject()
for ri,radius in enumerate(radii):
 params={'POINTS':p,'POLYGONS':g,'LOCAL_CRS':crs,'RADIUS':radius,'direct':'memory:','near':'memory:'}
 if recorded:assert recorded['runs'][ri]['radius_m']==radius
 context=QgsProcessingContext();context.setProject(project)
 outputs=processing.run(model,params,context=context)
 print('outputs',outputs.keys())
 by=defaultdict(list);edges=[]
 for f in outputs['direct'].getFeatures():
  pk=f['point_key'];gk=f['j_polygon_key']
  if QgsVariantUtils.isNull(gk):continue
  kind='interior' if g_map[gk].geometry().contains(p_map[pk].geometry()) else 'boundary'
  by[pk].append(gk);edges.append([pk,gk,kind])
 statuses={pk:'no_candidate' if not by[pk] else 'multiple_candidates' if len(by[pk])>1 else next(e[2]+'_unique' for e in edges if e[0]==pk) for pk in p_map}
 if radius:
  for f in outputs['near'].getFeatures():
   pk=f['point_key'];gk=f['j_polygon_key']
   if not by[pk] and not QgsVariantUtils.isNull(gk) and f['distance']<=radius:
    statuses[pk]='nearest_candidate';edges.append([pk,gk,'within_radius'])
 counts=dict(Counter(statuses.values()));print(radius,counts,len(edges))
 assert counts==({'interior_unique':47,'no_candidate':55} if radius==0 else {'interior_unique':47,'no_candidate':41,'nearest_candidate':14})
 assert len(edges)==(47 if radius==0 else 80)
 digest=hashlib.sha256(json.dumps({'edge':sorted(edges),'statuses':statuses},sort_keys=True,separators=(',',':')).encode()).hexdigest()
 run={'radius_m':radius,'counts':counts,'edge_count':len(edges),'result_sha256':digest,'note':notes[ri],
      'processing_command_with_model':model.asPythonCommand(params,context)}
 if recorded:
  assert all(run[k]==recorded['runs'][ri][k] for k in ('radius_m','counts','edge_count','result_sha256','note'))
 else:
  project.addMapLayer(save_layer(review_layer(p,statuses,notes[ri]),out/'reviews.gpkg',f'radius_{radius}',ri==0))
 runs.append(run);states.append(statuses)
if mode=='author':
 assert project.write(str(out/'review.qgz'))
 (out/'handoff.json').write_text(json.dumps({'source_sha256':raw_hashes,'qgis':Qgis.QGIS_VERSION,'model_sha256':sha(out/'point_review.model3'),'local_crs':spec,'runs':runs},indent=2))
else:
 reopened=QgsProject();assert reopened.read(str(out/'review.qgz'));layers={l.name():l for l in reopened.mapLayers().values()}
 for ri,radius in enumerate(radii):
  l=layers[f'radius_{radius}'];assert Path(l.source().split('|')[0]).resolve().parent==out;assert l.featureCount()==102 and next(f['review_note'] for f in l.getFeatures() if f['point_key']=='point-000001')==notes[ri]
 print('fresh process model replay, QGZ two review layers and notes all verified')
changes=Counter((states[0][k],states[1][k]) for k in states[0] if states[0][k]!=states[1][k]);assert changes=={('no_candidate','nearest_candidate'):14};print('comparison radius',radii,'changes',dict(changes));print(json.dumps({'mode':mode,'qgis':Qgis.QGIS_VERSION,'files':raw_hashes,'runs':runs,'changed_count':sum(changes.values())},indent=2))
os._exit(0)
