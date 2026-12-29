"""Browser and independent numerical verification of the public real Flensburg case."""
import argparse, csv, hashlib, json, math, sys, os, pathlib
from pathlib import Path
from shapely.geometry import shape, box
import rasterio
from playwright.sync_api import sync_playwright

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);ap.add_argument('case',type=Path);ap.add_argument('out',type=Path);ap.add_argument('--chromium',type=Path,required=True);a=ap.parse_args()
 P=a.case.resolve();ROOT=a.root.resolve();sys.path.insert(0,str(ROOT/'evaluation'))
 from guided_point_browser import serve
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 for k in ('TMP','TEMP','TMPDIR'):os.environ[k]=str(out)
 source=P/'source.geojson';target=P/'target.geojson';ras=P/'residential-footprint-density.tif';obs=P/'observations.csv'
 refs=json.loads((P/'independent-expected.json').read_text(encoding='utf-8'));meta=json.loads((P/'case-input-audit.json').read_text(encoding='utf-8'))
 S=json.loads(source.read_text());T=json.loads(target.read_text())
 # independent explicit source/pixel/target triple-intersection calculation, no application engine import
 sources=[(shape(f['geometry']),f['properties']['pre1919_count']) for f in S['features']]
 targets=[(f['id'],shape(f['geometry'])) for f in T['features']]
 with rasterio.open(ras) as ds:
  vals=ds.read(1);pixels=[]
  for i in range(ds.height):
   for j in range(ds.width):
    x,y=ds.transform*(j,i);xx,yy=ds.transform*(j+1,i+1)
    pixels.append((box(x,yy,xx,y),float(vals[i,j])))
 independent={}
 for ident,t in targets:
  u=w=0
  for s,v in sources:
   inter=s.intersection(t)
   if inter.area==0:continue
   u+=v*inter.area/s.area
   denom=sum(g.intersection(s).area*d for g,d in pixels)
   numerator=sum(g.intersection(inter).area*d for g,d in pixels)
   w+=v*numerator/denom if denom else 0
  independent[ident]={'uniform':u,'auxiliary':w,'observed':refs[ident]['observed']}
  assert math.isclose(u,refs[ident]['uniform'],abs_tol=1e-10) and math.isclose(w,refs[ident]['auxiliary'],abs_tol=1e-10)
 err=[];ext=[];sizes={}
 with serve(ROOT,out) as url,sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=['--no-sandbox','--disable-background-networking','--no-proxy-server'])
  ctx=browser.new_context(viewport={'width':1600,'height':1000},accept_downloads=True)
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url+'/') else(ext.append(r.request.url),r.abort()))
  page=ctx.new_page();page.on('pageerror',lambda e:err.append(str(e)))
  page.goto(url+'/home');page.locator('[data-open="weighted"]').click();page.locator('a.open[href="/ancillary-area"]').click();page.wait_for_load_state('networkidle');l=page.locator
  l('#mode').select_option('raster_density');l('#lang').select_option('zh-CN')
  for id,path in [('source',source),('target',target),('ancillary',ras)]:
   l('#'+id).set_input_files(path);page.get_by_text(path.name,exact=True).wait_for(timeout=20000)
  l('#field').select_option('pre1919_count');l('#unit').fill('buildings with residential space, pre-1919');l('#weightUnit').fill('mapped residential footprint fraction')
  l('#reference').fill('Destatis Zensus2022 15 May 2022 published-cell totals; OSM retrieved 2026-12-29 explicit residential footprint union, not complete 2022 inventory; independent proxy, same-source held-out targets; absent rows excluded')
  l('#confirm').check();assert l('#run').is_enabled();l('#run').click();l('#results').wait_for(state='visible',timeout=60000)
  def download(id,name):
   with page.expect_download() as h:l('#'+id).click()
   p=out/name;h.value.save_as(p);return p
  ev=download('evidence','allocation.json');r0=json.loads(ev.read_text(encoding='utf-8'))
  assert math.isclose(r0['totals']['uniform_allocated'],330,abs_tol=1e-7) and math.isclose(r0['totals']['ancillary_allocated'],330,abs_tol=1e-7)
  assert abs(r0['totals']['uniform_residual'])<1e-7 and abs(r0['totals']['ancillary_residual'])<1e-7
  l('#observationValidation summary').first.click();l('#validationFile').set_input_files(obs);page.get_by_text(obs.name,exact=True).wait_for()
  l('#validationTargetId').select_option('feature_id');assert l('#validationVariant').input_value()=='both'
  l('#validationObsUnit').fill('buildings with residential space, pre-1919');l('#validationEstimateDate').fill('2022-05-15');l('#validationObsDate').fill('2022-05-15')
  l('#validationReference').fill('Official Destatis 100m published pre-1919 counts; same-source controlled aggregation test, not independently measured truth')
  l('#validationRelationship').select_option('same_source');l('#validationCoverage').fill('100');l('#validationConfirm').check();l('#validationRun').click();l('#validationResults').wait_for(state='visible',timeout=60000)
  vf=download('validationJSON','validation.json');v=json.loads(vf.read_text(encoding='utf-8'))
  assert v['metrics']['uniform']['scored']==v['metrics']['auxiliary']['scored']==len(independent)
  for row in v['rows']:
   q=independent[row['stable_id']]
   for m in ['uniform','auxiliary']:assert math.isclose(row['models'][m]['estimate'],q[m],rel_tol=1e-10,abs_tol=1e-8),(row['stable_id'],m)
  metrics={}
  for m in ['uniform','auxiliary']:
   errors=[q[m]-q['observed'] for q in independent.values()];rel=[abs(q[m]-q['observed'])/q['observed'] for q in independent.values() if q['observed']>0]
   metrics[m]={'mae':sum(map(abs,errors))/len(errors),'rmse':math.sqrt(sum(e*e for e in errors)/len(errors)),'bias':sum(errors)/len(errors),'mean_absolute_relative_error':sum(rel)/len(rel)}
   for key,val in metrics[m].items():assert math.isclose(val,v['metrics'][m][key],abs_tol=1e-8,rel_tol=1e-10),(m,key)
  l("#validationStrata summary").click()
  strata=[json.loads(x) for x in l("#validationStrata tbody tr").evaluate_all("(rows)=>rows.map(r=>r.dataset.stratum)")]
  assert len(strata)==4
  for z in strata:
   samples=[q for q in independent.values() if (q["observed"]==0 if z["group"]=="zero" else q["observed"]>0)]
   errors=[q[z["model"]]-q["observed"] for q in samples]
   assert z["n"]==len(samples)==(93 if z["group"]=="zero" else 48)
   assert z["relative_n"]==(0 if z["group"]=="zero" else 48)
   assert math.isclose(z["mae"],sum(map(abs,errors))/len(errors),abs_tol=1e-8)
   assert math.isclose(z["rmse"],math.sqrt(sum(e*e for e in errors)/len(errors)),abs_tol=1e-8)
   assert math.isclose(z["bias"],sum(errors)/len(errors),abs_tol=1e-8)
   if z["group"]=="zero":assert z["mare"] is None
   else:assert math.isclose(z["mare"],sum(abs(q[z["model"]]-q["observed"])/q["observed"] for q in samples)/len(samples),abs_tol=1e-8)
  (out/"strata.json").write_text(json.dumps(strata,indent=2))
  l("#validationStrata").scroll_into_view_if_needed();page.screenshot(path=out/"strata-zh.png")
  for id,name in [('validationCSV','validation.csv'),('validationGeo','validation.geojson')]:download(id,name)
  for name in ['difference','uniform_error','auxiliary_error']:
   l('#validationMapView').select_option(name);l('#validationMapDock').scroll_into_view_if_needed();page.screenshot(path=str(out/f'{name}-zh.png'))
  l('#lang').select_option('en');l('#validationMapView').select_option('auxiliary_error');l('#validationMapDock').scroll_into_view_if_needed();page.screenshot(path=str(out/'auxiliary-error-en.png'))
  l('#observationValidation details summary').first.click();l('#validationSaved').set_input_files(vf);page.get_by_text(vf.name,exact=True).wait_for();l('#validationRestore').click();l('#validationConfirm').check();l('#validationVerify').click();l('#validationResults').wait_for(state='visible',timeout=60000)
  assert download('validationJSON','validation-reopened.json').read_bytes()==vf.read_bytes()
  l('#reference').fill('changed settings');assert l('#validationJSON').is_disabled()
  ctx.close();browser.close()
 assert not err and not ext,(err,ext)
 report={'case':meta,'metrics':v['metrics'],'independent_metrics':metrics,'counts':v['counts'],'balance':v['balance'],'allocation_sha256':r0['sha256'],'validation_sha256':v['sha256'],'paired_sample_sha256':v['pair_sample_sha256'],'reopen_byte_equal':True,'changed_input_locked':True,'errors':err,'external_requests':ext,'scope':'Same-source controlled public Flensburg 2022 pre-1919 grid verification; current OSM residential footprint proxy, not historic complete coverage or measured heat.'}
 (out/'benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps({k:report[k] for k in ['independent_metrics','counts','balance','reopen_byte_equal','errors','external_requests']},indent=2))
if __name__=='__main__':main()
