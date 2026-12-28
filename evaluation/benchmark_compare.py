"""Compare independently generated benchmark rows, not tools' internal hashes."""
from pathlib import Path
import argparse,json,math,statistics

def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def j(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def unwrap(doc):return doc.get('result',doc)
def close(a,b,abs_tol=1e-8,rel_tol=1e-8):return math.isclose(a,b,abs_tol=abs_tol,rel_tol=rel_tol)
def maximum(errors):return max(errors,default=0.0)

def copilot_point(doc):
    p=unwrap(doc)
    return {'points':[{'point_key':r['point_key'],'source_id_json':j(r['source_id']),'status':r['status'],'candidate_count':r['candidate_count']} for r in p['cases']],
            'polygons':[{'polygon_key':r['polygon_key'],'source_id_json':j(r['source_id'])} for r in p['polygons']],
            'edges':[{'point_key':r['point_key'],'polygon_key':c['polygon_key'],'relation':c['relation'],'distance_m':c['distance_m']} for r in p['cases'] for c in r['candidates']]}
def copilot_area(doc):
    p=unwrap(doc)
    return {'source':[{'source_key':r['source_key'],'source_id_json':j(r['source_id']),'source_value':r['value'],'area_m2':r['area_m2'],'allocated_estimate':r['allocated'],'residual_total':r['residual'],'coverage_fraction':r['coverage_fraction']} for r in p['sources']],
            'target':[{'target_key':r['target_key'],'source_id_json':j(r['source_id']),'allocated_estimate':r['allocated'],'coverage_fraction':r['coverage_fraction'],'edge_count':r['edge_count']} for r in p['targets']],
            'edges':[{'source_key':e['source_key'],'target_key':e['target_key'],'intersection_area_m2':e['intersection_area_m2'],'weight':e['weight'],'allocation_estimate':e['allocation']} for e in p['edges']],
            'totals':p['totals']}
def point_compare(expected,other):
    for key,k in [('points','point_key'),('polygons','polygon_key')]:
        a={r[k]:r for r in expected[key]};b={r[k]:r for r in other[key]};assert a.keys()==b.keys()
        for uid,row in a.items():
            fields=('source_id_json','status','candidate_count') if key=='points' else ('source_id_json',)
            assert all(row[field]==b[uid][field] for field in fields),(uid,row,b[uid])
    a={(r['point_key'],r['polygon_key']):r for r in expected['edges']};b={(r['point_key'],r['polygon_key']):r for r in other['edges']};assert a.keys()==b.keys()
    err=[]
    for k,row in a.items():
        q=b[k];assert row['relation']==q['relation'] and close(row['distance_m'],q['distance_m'],1e-6),(row,q);err.append(abs(row['distance_m']-q['distance_m']))
    return {'point_rows':len(expected['points']),'polygon_rows':len(expected['polygons']),'edge_rows':len(a),'max_abs_distance_delta_m':maximum(err),'all_status_id_and_edges_match':True}
def area_compare(expected,other):
    err={}
    for table,key,fields,exact in [('source','source_key',['source_value','area_m2','allocated_estimate','residual_total','coverage_fraction'],['source_id_json']),('target','target_key',['allocated_estimate','coverage_fraction'],['source_id_json','edge_count']),('edges',None,['intersection_area_m2','weight','allocation_estimate'],[])]:
        ix=lambda r:r[key] if key else (r['source_key'],r['target_key'])
        a={ix(r):r for r in expected[table]};b={ix(r):r for r in other[table]};assert a.keys()==b.keys()
        for k,r in a.items():
            o=b[k];assert all(r[f]==o[f] for f in exact),(r,o)
            for f in fields:
                v,w=r[f],o[f];tol=1e-7 if 'area_m2' in f else 1e-8;assert close(v,w,tol),(k,f,v,w);err.setdefault(table+'.'+f,[]).append(abs(v-w))
    return {'source_rows':len(expected['source']),'target_rows':len(expected['target']),'edge_rows':len(expected['edges']),'all_ids_and_values_match':True,'max_abs_field_delta':{k:maximum(v) for k,v in err.items()}}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('python_root',type=Path);p.add_argument('copilot_root',type=Path);p.add_argument('output',type=Path);p.add_argument('--qgis',type=Path,help='Independent QGIS standardized result JSON');a=p.parse_args()
    reports={}
    for i in range(1,4):
        py=load(a.python_root/f'run{i}'/'results.json');po=a.copilot_root/f'point-{i}';ar=a.copilot_root/f'area-{i}'
        point25=point_compare(py['point25'],copilot_point(load(po/'original.json')));area=area_compare(py['area'],copilot_area(load(ar/'original.json')))
        point0=point_compare(py['point0'],copilot_point(load(po/'radius-0-result.json'))) if (po/'radius-0-result.json').exists() else {'status':'no exported row-level 0m artifact; counts only in other report'}
        reports[f'run{i}']={'point0':point0,'point25':point25,'area':area}
    if a.qgis:
        q=load(a.qgis);py=load(a.python_root/'run1'/'results.json');reports['qgis']={}
        for key in ('point0','point25'):
            if key in q:reports['qgis'][key]=point_compare(py[key],q[key])
        if 'area' in q:reports['qgis']['area']=area_compare(py['area'],q['area'])
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(reports,indent=2),encoding='utf8');print(json.dumps(reports,indent=2))
if __name__=='__main__':main()