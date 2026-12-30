"""Rebuild the expanded-tag frozen public case from exact retained raw inputs.
No network calls, no raw OSM output, no thesis or supplier data. A new OSM
snapshot is a different experiment; never pretend it matches this pack.
"""
import argparse,hashlib,shutil,sys,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import from_origin
from pyproj import Transformer
from shapely.geometry import Polygon,box
from shapely.ops import transform,unary_union
from shapely.strtree import STRtree
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from public_case import CLOUD_FILES,local_pack

OSM_SHA='0e462b1fe04ec95f8e7689f6f651adce0880c625d1fba214cffc6538fdcee336'
SCOPE=(4282000,3519000,4285000,3520000)
QUAL={'apartments','residential','house','detached','semidetached_house','terrace','bungalow','dormitory','farm','cabin','static_caravan'}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('census_zip','osm_xml','out'):p.add_argument(k,type=Path)
 a=p.parse_args()
 if sha(a.census_zip)!=CLOUD_FILES['census.zip'][1] or sha(a.osm_xml)!=OSM_SHA:
  raise SystemExit('Exact archived public originals required; newer source bytes are not the frozen experiment.')
 a.out.mkdir(parents=True,exist_ok=False)
 root=ET.parse(a.osm_xml).getroot()
 nodes={n.attrib['id']:(float(n.attrib['lon']),float(n.attrib['lat'])) for n in root.findall('node')}
 tr=Transformer.from_crs(4326,3035,always_xy=True).transform
 g=[]
 for w in root.findall('way'):
  tags={t.attrib['k']:t.attrib['v'] for t in w.findall('tag')};ids=[n.attrib['ref'] for n in w.findall('nd')]
  if tags.get('building') not in QUAL or len(ids)<4 or ids[0]!=ids[-1] or not all(i in nodes for i in ids):continue
  q=transform(tr,Polygon([nodes[i] for i in ids]))
  if q.is_valid and not q.is_empty and q.intersects(box(*SCOPE)):g.append(q)
 assert len(g)==1084
 idx=STRtree(g);arr=np.zeros((10,30),'float32')
 for r in range(10):
  for c in range(30):
   pix=box(SCOPE[0]+c*100,SCOPE[3]-(r+1)*100,SCOPE[0]+(c+1)*100,SCOPE[3]-r*100)
   intersects=[pix.intersection(g[i]) for i in idx.query(pix,predicate='intersects')]
   arr[r,c]=unary_union(intersects).area/10000 if intersects else 0
 weight=a.out/'residential-footprint-density.tif'
 with rasterio.open(weight,'w',driver='GTiff',width=30,height=10,count=1,dtype='float32',crs='EPSG:3035',transform=from_origin(SCOPE[0],SCOPE[3],100,100)) as d:d.write(arr,1)
 with rasterio.open(weight) as src:
  with rasterio.open(a.out/'sqrt-residential-density.tif','w',**src.profile) as dst:dst.write(np.sqrt(src.read(1)),1)
 shutil.copyfile(a.census_zip,a.out/'census.zip')
 if local_pack(a.out)!='dec29-expanded-residential':
  raise SystemExit('Raster bytes differ from frozen pack (software/version/encoding may differ); retain as a separate user-defined experiment, not frozen replay.')
 print('Frozen expanded-tag pack verified; 1084 valid mapped footprints in scope. No raw OSM records exported.')
if __name__=='__main__':main()
