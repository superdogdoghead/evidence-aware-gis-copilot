"""Independent aligned-grid arithmetic check against the actual case ZIP.
No Copilot analysis imports; read original national archive / native TIFFs.
"""
import argparse,csv,io,json,math,zipfile
from collections import defaultdict
from pathlib import Path
import rasterio

BOUNDS=(4282000,3519000,4285000,3520000)

def check(pack,bundle):
 fine=defaultdict(list);coarse={}
 with zipfile.ZipFile(pack/'census.zip') as archive:
  for scale in ('100m','1km'):
   member=next(n for n in archive.namelist() if n.endswith('_'+scale+'-Gitter.csv'))
   with archive.open(member) as raw:
    for r in csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'),delimiter=';'):
     x=int(r['x_mp_'+scale]);y=int(r['y_mp_'+scale])
     if not(BOUNDS[0]<=x<BOUNDS[2] and BOUNDS[1]<=y<BOUNDS[3]):continue
     v=r['Vor1919'];val=0 if v in ('-','–','−') else int(v) if v else None
     if val is None:continue
     k=(x//1000,y//1000)
     if scale=='100m':fine[k].append((x,y,val))
     else:coarse[k]=val
 assert sum(map(len,fine.values()))==141 and sum(coarse.values())==376
 refs={};expected={};weights=[];grids=[]
 for name in ('residential-footprint-density.tif','sqrt-residential-density.tif'):
  with rasterio.open(pack/name) as raster:
   assert raster.crs.to_epsg()==3035 and raster.res==(100.,100.)
   weights.append(raster.read(1));grids.append(raster.transform)
 for k,rows in fine.items():
  total=sum(v for _,_,v in rows)
  w=[[float(a[int((BOUNDS[3]-y)//100),int((x-BOUNDS[0])//100)]) for x,y,_ in rows] for a in weights]
  sums=[math.fsum(wi) for wi in w]
  assert all(s>0 for s in sums)
  for i,(x,y,val) in enumerate(rows):
   ident=f'cell:{x//100}/{y//100}';refs[ident]=val
   expected[ident]=[total/len(rows),total*w[0][i]/sums[0],total*w[1][i]/sums[1]]
 with zipfile.ZipFile(bundle) as z:chain=json.loads(z.read('chain.json'))
 actual={r['stable_id']:r for r in chain['scenario']['rows']}
 assert len(actual)==300
 for k,r in actual.items():
  if k not in refs:assert r['observation'] is None and r['values']==[None,None,None];continue
  assert r['observation']==refs[k]
  for a,b in zip(r['values'],expected[k]):assert math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-10),(k,a,b)
 for i,m in enumerate(chain['scenario']['models']):
  abs_errors=[abs(v[i]-refs[k]) for k,v in expected.items()]
  positive_rel=[abs(v[i]-refs[k])/refs[k] for k,v in expected.items() if refs[k]>0]
  metric=m['reference_metrics'];n=len(refs)
  assert math.isclose(metric['mae'],math.fsum(abs_errors)/n,abs_tol=1e-10)
  assert math.isclose(metric['rmse'],math.sqrt(math.fsum(e*e for e in abs_errors)/n),abs_tol=1e-10)
  assert math.isclose(metric['mean_absolute_relative_error'],math.fsum(positive_rel)/len(positive_rel),abs_tol=1e-10)
  assert math.isclose(math.fsum(v[i] for v in expected.values()),330,abs_tol=1e-9)
 return {'checked_estimates':len(refs)*3,'unpublished_slots':len(actual)-len(refs),'independent_metrics_match':True,'coarse_total':sum(coarse.values())}

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('bundle',type=Path);a=p.parse_args();print(json.dumps(check(a.pack,a.bundle),indent=2))
