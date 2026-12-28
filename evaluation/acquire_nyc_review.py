"""Acquire a small OTI/OSM building-footprint review pair for local evaluation.

This explicit network acquisition utility is separate from the offline app. It
never uploads records, and it does not redistribute data. Use a fresh output
folder; retain source files/manifest for exact reruns. Live inputs may change.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from shapely.geometry import Polygon, box, shape

BBOX=(-74.009,40.676,-74.005,40.679)
NYC='https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services/BUILDING_view/FeatureServer/0/query'
OSM='https://api.openstreetmap.org/api/0.6/map?bbox='
MAX_BYTES=20_000_000


def acquire(out):
    out.mkdir(parents=True,exist_ok=False)
    query={'where':'1=1','geometry':','.join(map(str,BBOX)),'geometryType':'esriGeometryEnvelope',
           'inSR':'4326','spatialRel':'esriSpatialRelIntersects','f':'geojson',
           'outFields':'OBJECTID,HEIGHT_ROOF,GEOM_SOURCE,CONSTRUCTION_YEAR','outSR':'4326','returnGeometry':'true'}
    urls={'nyc_buildings_source.geojson':NYC+'?'+urllib.parse.urlencode(query),
          'osm_source.xml':OSM+','.join(map(str,BBOX))}
    manifest={'extent_wgs84':BBOX,'acquired_utc':datetime.now(timezone.utc).isoformat(),'sources':[]}
    for name,url in urls.items():
        request=urllib.request.Request(url,headers={'User-Agent':'GIS Copilot open data bounded test contact github.com/superdogdoghead/evidence-aware-gis-copilot'})
        with urllib.request.urlopen(request,timeout=45) as response:
            raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError('Study-area response exceeds acquisition budget')
        (out/name).write_bytes(raw)
        manifest['sources'].append({'file':name,'url':url,'sha256':hashlib.sha256(raw).hexdigest()})
    extent=box(*BBOX)
    doc=json.loads((out/'nyc_buildings_source.geojson').read_text(encoding='utf8'))
    if doc.get('exceededTransferLimit') or doc.get('error'):raise ValueError('NYC response incomplete or invalid')
    original=len(doc['features'])
    def admitted(f):
        if not f.get('geometry'):return False
        g=shape(f['geometry'])
        return g.geom_type in ('Polygon','MultiPolygon') and g.is_valid and extent.covers(g)
    doc['features']=[f for f in doc['features'] if admitted(f)]
    doc.pop('crs',None) # The endpoint explicitly requested WGS84.
    (out/'nyc-primary.geojson').write_text(json.dumps(doc),encoding='utf8')
    root=ET.parse(out/'osm_source.xml').getroot()
    nodes={n.attrib['id']:(float(n.attrib['lon']),float(n.attrib['lat'])) for n in root.findall('node')}
    features=[]; total=0; relation_count=0
    for rel in root.findall('relation'):
        tags={t.attrib['k']:t.attrib['v'] for t in rel.findall('tag')}
        relation_count+=int('building' in tags)
    for way in root.findall('way'):
        tags={t.attrib['k']:t.attrib['v'] for t in way.findall('tag')}
        refs=[n.attrib['ref'] for n in way.findall('nd')]
        if 'building' not in tags or tags['building']=='no':continue
        total+=1
        if len(refs)<4 or refs[0]!=refs[-1] or not all(n in nodes for n in refs):continue
        ring=[nodes[n] for n in refs]; g=Polygon(ring)
        if not g.is_valid or not extent.covers(g):continue
        features.append({'type':'Feature','id':way.attrib['id'],
                         'properties':{'osm_way_id':way.attrib['id'],'building':tags['building']},
                         'geometry':{'type':'Polygon','coordinates':[ring]}})
    (out/'osm-reference.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features}),encoding='utf8')
    manifest['selection']={'nyc_original':original,'nyc_fully_inside_valid':len(doc['features']),
          'osm_building_tagged_ways':total,'osm_fully_inside_valid_closed_ways':len(features),
          'osm_building_relations_omitted':relation_count,
          'limitation':'Only fully-contained valid polygon records, OSM closed ways only, omit relations; correspondence not identity or completeness; live timestamp.'}
    for name in ('nyc-primary.geojson','osm-reference.geojson'):
        manifest[name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print(json.dumps(manifest['selection']))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args();acquire(args.out)
