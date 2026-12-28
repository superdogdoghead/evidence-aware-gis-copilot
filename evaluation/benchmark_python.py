"""Independent scripted GIS workflow benchmark (no Copilot imports)."""
import argparse,csv,hashlib,json,math,os,statistics,subprocess,sys,time
from pathlib import Path

def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def write_json(path,x):path.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
def csv_out(path,rows):
    with path.open('w',newline='',encoding='utf8') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def worker(a):
    import numpy as np, shapely, pyogrio, pyproj
    from shapely.geometry import shape
    from shapely import transform,to_wkb
    from pyproj import CRS,Transformer
    from pyogrio.raw import write
    begin=time.perf_counter();a.out.mkdir(parents=True,exist_ok=True)
    files={'points':a.point/'osm-tagged-points.geojson','polygons':a.point/'nyc-primary.geojson','source':a.area/'census-tracts.geojson','target':a.area/'voting-districts.geojson'}
    fingerprints={k:sha(p.read_bytes()) for k,p in files.items()};data={k:read(p)['features'] for k,p in files.items()}
    if a.manifest:
        old=read(a.manifest)
        if fingerprints!=old['source_sha256']:raise ValueError('Changed input source bytes; refusal to reuse review notes')
    geo={k:[shape(f['geometry']) for f in rows] for k,rows in data.items()}
    if any(not g.is_valid or g.is_empty for rows in geo.values() for g in rows):raise ValueError('Invalid input geometry; benchmark excludes invalid source fixtures')
    compute_start=time.perf_counter()
    def projection(groups,kind):
        bounds=[g.bounds for k in groups for g in geo[k]];lo=[min(b[i] for b in bounds) for i in (0,1)];hi=[max(b[i] for b in bounds) for i in (2,3)];lon,lat=[(x+y)/2 for x,y in zip(lo,hi)]
        crs=CRS.from_proj4(f'+proj={kind} +lat_0={lat:.12f} +lon_0={lon:.12f} +datum=WGS84 +units=m +no_defs +type=crs');t=Transformer.from_crs('EPSG:4326',crs,always_xy=True)
        return crs,{k:[transform(g,t.transform,interleaved=False) for g in geo[k]] for k in groups}
    aeqd,mp=projection(['points','polygons'],'aeqd');laea,ma=projection(['source','target'],'laea')
    keys=lambda role,i:f'{role}-{i+1:06d}'
    def point_task(radius):
        rows=[];edges=[]
        for i,p in enumerate(geo['points']):
            hits=[(j,'interior' if g.contains(p) else 'boundary',0.0) for j,g in enumerate(geo['polygons']) if g.covers(p)]
            if hits:status='multiple_candidates' if len(hits)>1 else hits[0][1]+'_unique'
            else:
                hits=[(j,'within_radius',mp['points'][i].distance(g)) for j,g in enumerate(mp['polygons']) if radius>0 and mp['points'][i].distance(g)<=radius];status='nearest_candidate' if hits else 'no_candidate'
            hits.sort(key=lambda t:(t[2],t[0]));key=keys('point',i)
            rows.append({'point_key':key,'source_id_json':canonical(data['points'][i].get('id')),'status':status,'candidate_count':len(hits)})
            edges.extend({'point_key':key,'polygon_key':keys('polygon',j),'relation':rel,'distance_m':d} for j,rel,d in hits)
        return {'radius_m':radius,'points':rows,'polygons':[{'polygon_key':keys('polygon',j),'source_id_json':canonical(f.get('id'))} for j,f in enumerate(data['polygons'])],'edges':edges,'counts':{x:sum(r['status']==x for r in rows) for x in ('interior_unique','boundary_unique','multiple_candidates','nearest_candidate','no_candidate')}}
    p0,p25=point_task(0),point_task(25)
    # Fail closed on positive-area source intersections and target overlap within source support.
    for i,g in enumerate(ma['source']):
        for h in ma['source'][i+1:]:
            if g.intersection(h).area>0:raise ValueError('Positive-area source overlap')
    outside=[]
    for i,g in enumerate(ma['target']):
        for j,h in enumerate(ma['target'][i+1:],i+1):
            overlap=g.intersection(h)
            if overlap.area>0:
                if any(overlap.intersection(s).area>0 for s in ma['source']):raise ValueError('Positive target overlap within source support')
                outside.append({'target_key_a':keys('target',i),'target_key_b':keys('target',j),'overlap_area_m2':overlap.area})
    sources=[];targets=[];edges=[]
    for i,s in enumerate(ma['source']):
        value=data['source'][i]['properties']['POP100'];assert type(value) in (int,float) and math.isfinite(value) and value>=0
        key=keys('source',i);group=[]
        for j,t in enumerate(ma['target']):
            intersection=s.intersection(t).area
            if intersection>0:
                weight=intersection/s.area;group.append({'source_key':key,'target_key':keys('target',j),'intersection_area_m2':intersection,'weight':weight,'allocation_estimate':value*weight})
        edges.extend(group);allocated=math.fsum(e['allocation_estimate'] for e in group);area=math.fsum(e['intersection_area_m2'] for e in group)
        sources.append({'source_key':key,'source_id_json':canonical(data['source'][i].get('id')),'source_value':value,'area_m2':s.area,'allocated_estimate':allocated,'residual_total':value-allocated,'coverage_fraction':area/s.area})
    for j,t in enumerate(ma['target']):
        key=keys('target',j);group=[e for e in edges if e['target_key']==key];targets.append({'target_key':key,'source_id_json':canonical(data['target'][j].get('id')),'allocated_estimate':math.fsum(e['allocation_estimate'] for e in group),'coverage_fraction':math.fsum(e['intersection_area_m2'] for e in group)/t.area,'edge_count':len(group)})
    totals={'source_total':math.fsum(r['source_value'] for r in sources),'allocated_total':math.fsum(e['allocation_estimate'] for e in edges),'residual_total':math.fsum(r['residual_total'] for r in sources)};totals['conservation_error']=math.fsum([totals['source_total'],-totals['allocated_total'],-totals['residual_total']]);assert abs(totals['conservation_error'])<=max(1e-12*totals['source_total'],1e-10)
    area={'source':sources,'target':targets,'edges':edges,'outside_target_overlaps':outside,'totals':totals}
    compute_seconds=time.perf_counter()-compute_start
    note_point='point-000002';note_source='source-000001';assert next(r for r in p0['points'] if r['point_key']==note_point)['status']=='interior_unique'
    notes={'point':{note_point:'Benchmark review: candidate evidence only'},'area':{note_source:'Benchmark review: uniform area estimate'}}
    if a.manifest:notes=old['review_notes']
    def layer(path,name,rows,geometry=None):
        fields=list(rows[0]) if rows else []
        arrays=[np.array([r[k] for r in rows]) for k in fields]
        write(path,np.array([to_wkb(g) for g in geometry],dtype=object) if geometry is not None else None,arrays,fields,layer=name,driver='GPKG',geometry_type=(geometry[0].geom_type if len({g.geom_type for g in geometry})==1 else 'Unknown') if geometry else None,crs='EPSG:4326' if geometry is not None else None,promote_to_multi=False)
    for tag,result in [('point0',p0),('point25',p25)]:
        rows=[{**r,'review_note':notes['point'].get(r['point_key'],'')} for r in result['points']];path=a.out/(tag+'.gpkg');layer(path,'point_review',rows,geo['points']);layer(path,'polygon_review',result['polygons'],geo['polygons']);layer(path,'candidate_edges',result['edges']);csv_out(a.out/(tag+'-edges.csv'),result['edges'])
    path=a.out/'area.gpkg';layer(path,'source_allocation',[{**r,'review_note':notes['area'].get(r['source_key'],'')} for r in sources],geo['source']);layer(path,'target_allocation',targets,geo['target']);layer(path,'allocation_edges',edges);csv_out(a.out/'area-edges.csv',edges)
    output={'point0':p0,'point25':p25,'area':area};write_json(a.out/'results.json',output)
    manifest={'source_sha256':fingerprints,'review_notes':notes,'config':{'point_radius_m':[0,25],'native':'EPSG:4326','point_distance_crs':aeqd.to_string(),'area_crs':laea.to_string(),'field':'POP100','method':'uniform area weighting; no renormalization; estimates only'},'result_sha256':sha(canonical(output).encode()),'versions':{'python':sys.version,'shapely':shapely.__version__,'pyproj':pyproj.__version__,'pyogrio':pyogrio.__version__,'gdal':pyogrio.__gdal_version_string__}}
    if a.manifest:assert manifest['result_sha256']==old['result_sha256']
    write_json(a.out/'manifest.json',manifest);write_json(a.out/'timing.json',{'compute_seconds':compute_seconds,'worker_io_compute_export_seconds':time.perf_counter()-begin})

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path);p.add_argument('point',type=Path);p.add_argument('area',type=Path);p.add_argument('--worker',action='store_true');p.add_argument('--manifest',type=Path);a=p.parse_args()
    if a.worker:worker(a);return
    a.out.mkdir(parents=True,exist_ok=True);times=[]
    for i in range(3):
        target=a.out/f'run{i+1}';cmd=[sys.executable,'-B',__file__,str(target),str(a.point),str(a.area),'--worker'];
        if i:cmd+=['--manifest',str(a.out/'run1'/'manifest.json')]
        start=time.perf_counter();subprocess.run(cmd,check=True,env={**os.environ,'PROJ_NETWORK':'OFF'});elapsed=time.perf_counter()-start;times.append({**read(target/'timing.json'),'fresh_process_end_to_end_seconds':elapsed})
    report={'runs':times,'median':{k:statistics.median(r[k] for r in times) for k in times[0]},'manifest':read(a.out/'run1'/'manifest.json'),'result_summary':{}}
    result=read(a.out/'run1'/'results.json');report['result_summary']={'point0':{**result['point0']['counts'],'edges':len(result['point0']['edges'])},'point25':{**result['point25']['counts'],'edges':len(result['point25']['edges'])},'area':{**result['area']['totals'],'edges':len(result['area']['edges'])}};write_json(a.out/'report.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
