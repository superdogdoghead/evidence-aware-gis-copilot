"""Real browser acceptance for native raster weighted allocation. Public TIFF + synthetic support/total."""
import argparse,base64,csv,hashlib,json,math,sys
from pathlib import Path
import rasterio
from shapely.geometry import box,mapping
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from generic_raster_weighted import demo
sys.path.insert(0,str(ROOT/'tests'))
from test_grid_allocation_workflow import inputs
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
import numpy as np

def main():
 p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("public_raster",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 public=a.public_raster.resolve()
 assert hashlib.sha256(public.read_bytes()).hexdigest()=="d7cbe932c7ed74a627706a9e9df99f706df3e5abc7d45a49e9d00677a6b09eb4"
 with rasterio.open(public) as ds:
  values=ds.read(1)[300:302,350:353].astype(float);assert (ds.read_masks(1)[300:302,350:353]>0).all()
  a0,_,c,_,e,f=tuple(ds.transform)[:6];x=c+350*a0;y=f+300*e
  crs=ds.crs.to_string()
  def geom(c0,c1):return box(x+c0*a0,y+2*e,x+c1*a0,y)
  def doc(rows):return {"type":"FeatureCollection","crs":{"type":"name","properties":{"name":crs}},"features":[{"type":"Feature","id":k,"geometry":mapping(g),"properties":p} for k,g,p in rows]}
  source=doc([("S",geom(0,3),{"total":120})]);target=doc([("T1",geom(0,1.5),{}),("T2",geom(1.5,2.5),{}),("OUT",geom(4,4.5),{})])
  cols=values.sum(axis=0);w1=(cols[0]+cols[1]/2)/sum(cols)*120;w2=(cols[1]/2+cols[2]/2)/sum(cols)*120
 sfile=out/"public-test-source.geojson";tfile=out/"public-test-target.geojson"
 sfile.write_text(json.dumps(source),encoding="utf-8");tfile.write_text(json.dumps(target),encoding="utf-8")
 d=demo();sf=out/"demo-source.geojson";tf=out/"demo-target.geojson";rf=out/"demo-raster.tif"
 sf.write_text(d["source_raw"],encoding="utf-8");tf.write_text(d["target_raw"],encoding="utf-8");rf.write_bytes(base64.b64decode(d["raster_base64"]))
 obs=out/"synthetic-observations.csv";obs.write_text("id,observed\nT1,15\nT2,0\nOUT,20\n",encoding="utf-8")
 errors=[];external=[];sizes={}
 with serve(ROOT,out) as url,sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
  def start(lang="en"):
   ctx=browser.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
   ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/home")
   page.locator('[data-open="weighted"]').click();page.locator('a.open[href="/ancillary-area"]').click();page.wait_for_load_state("networkidle");page.locator("#lang").select_option(lang);return ctx,page
  def download(page,id,fn):
   with page.expect_download() as h:page.locator("#"+id).click()
   dest=out/fn;h.value.save_as(dest);return dest
  def setup(page,source,target,ras,field,crs,mode="raster_density"):
   l=page.locator;l("#mode").select_option(mode)
   for id,path in (("source",source),("target",target),("ancillary",ras)):
    l("#"+id).set_input_files(path);page.get_by_text(path.name,exact=True).wait_for(timeout=20000)
   l("#field").select_option(field);l("#unit").fill("people");l("#weightUnit").fill("hypothetical relative index")
   l("#reference").fill("Arithmetic demonstration only; source total and target areas stipulated, not observed population.")
   assert l("#ancillaryCRS").input_value()==crs
   assert l("#run").is_disabled();l("#confirm").check();assert l("#run").is_enabled()
   l("#run").click();l("#results").wait_for(state="visible",timeout=30000)
  ctx,page=start("zh-CN");l=page.locator;setup(page,sf,tf,rf,"people","EPSG:3035")
  ev=download(page,"evidence","demo-evidence.json");r=json.loads(ev.read_text(encoding="utf-8"))
  assert r["totals"]["ancillary_allocated"]==60 and r["totals"]["ancillary_residual"]==60
  assert [t["ancillary_estimate"] for t in r["targets"]]==[15,45,None]
  g=json.loads(download(page,"geojson","demo-target.geojson").read_text(encoding="utf-8"));assert g["features"][-1]["properties"]["ancillary_estimate"] is None
  download(page,"csv","demo.csv");page.screenshot(path=out/"raster-weighted-demo-zh.png")
  l("#observationValidation summary").first.click();l("#validationFile").set_input_files(obs);page.get_by_text(obs.name,exact=True).wait_for()
  l("#validationTargetId").select_option("feature_id");assert l("#validationVariant").input_value()=="both"
  l("#validationObsUnit").fill("people");l("#validationEstimateDate").fill("2020");l("#validationObsDate").fill("2020")
  l("#validationReference").fill("Synthetic holdout only");l("#validationRelationship").select_option("same_source")
  l("#validationConfirm").check();l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  vr=json.loads(download(page,"validationJSON","paired.json").read_text(encoding="utf-8"));assert vr["counts"]["scored"]==2 and vr["metrics"]["auxiliary"]["mae"]==22.5
  l("#validationMapDock").scroll_into_view_if_needed();page.screenshot(path=out/"raster-weighted-validation-zh.png")
  l("#reference").fill("changed");assert l("#evidence").is_disabled() and l("#validationJSON").is_disabled()
  l("#reference").fill(r["config"]["metadata_reference"]);l("#confirm").check()
  l("details").filter(has=l("#saved")).locator("summary").click();l("#saved").set_input_files(ev);page.get_by_text(ev.name,exact=True).wait_for()
  l("#restore").click();l("#confirm").check();l("#verify").click();l("#results").wait_for(state="visible")
  assert download(page,"evidence","reopened.json").read_bytes()==ev.read_bytes()
  page.set_viewport_size({"width":390,"height":844});sizes["mobile"]=page.evaluate("()=>[innerWidth,document.documentElement.scrollWidth]");assert sizes["mobile"][1]<=391
  page.screenshot(path=out/"raster-weighted-mobile-zh.png");ctx.close()
  ctx,page=start();l=page.locator;setup(page,sfile,tfile,public,"total",crs,"raster_pixel_total")
  rr=json.loads(download(page,"evidence","public-evidence.json").read_text(encoding="utf-8"))
  for t,w,u in zip(rr["targets"],[w1,w2,None],[60,40,None]):
   if w is None:assert t["ancillary_estimate"] is None and t["uniform_estimate"] is None
   else:assert math.isclose(t["ancillary_estimate"],w,rel_tol=1e-10) and math.isclose(t["uniform_estimate"],u,rel_tol=1e-10)
  assert math.isclose(rr["totals"]["ancillary_residual"],120-w1-w2,rel_tol=1e-10)
  page.screenshot(path=out/"raster-weighted-public-en.png");ctx.close()
  # Direct grid support handoff: one 100m source over two 50m × 100m pixels.
  payload=inputs(single=True);gridfile=out/"grid-points.geojson";gridfile.write_text(payload["grid_raw"],encoding="utf-8")
  gridtarget=out/"grid-target.geojson";gridtarget.write_text(payload["target_raw"],encoding="utf-8")
  with MemoryFile() as mem:
   with mem.open(driver="GTiff",width=2,height=1,count=1,dtype="float32",crs="EPSG:3035",transform=from_origin(4321000,3210100,50,100)) as ds:ds.write(np.array([[1,3]],dtype="float32"),1)
   gridraster=out/"grid-raster.tif";gridraster.write_bytes(mem.read())
  ctx=browser.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
  ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
  page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/grid-support?workflow=1");page.wait_for_load_state("networkidle");l=page.locator
  l("#source").set_input_files(gridfile);page.get_by_text(gridfile.name,exact=True).wait_for()
  for id,k in (("crs","crs"),("size","size_m"),("originX","origin_x"),("originY","origin_y"),("metadata","metadata_reference")):l("#"+id).fill(payload["grid_config"][k])
  l("#position").select_option("center");l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");l("#flowStart").click()
  l("#flowTarget").set_input_files(gridtarget);page.get_by_text(gridtarget.name,exact=True).wait_for()
  l("#flowField").select_option("people");l("#flowUnit").fill("people");l("#flowMethod").select_option("raster")
  l("#flowAux").set_input_files(gridraster);page.get_by_text(gridraster.name,exact=True).wait_for();l("#flowWeightUnit").fill("relative density");l("#flowAuxReference").fill("Synthetic two source pixels; arithmetic only")
  l("#flowConfirm").check();assert l("#flowRun").is_enabled();l("#flowRun").click();l("#flowOutcome").wait_for(state="visible")
  gridEvidence=download(page,"flowEvidence","grid-evidence.json");gr=json.loads(gridEvidence.read_text(encoding="utf-8"))
  assert gr["downstream_result"]["totals"]["uniform_allocated"]==50 and gr["downstream_result"]["totals"]["ancillary_allocated"]==25
  assert gr["raster_raw_sha256"]==hashlib.sha256(gridraster.read_bytes()).hexdigest()
  page.screenshot(path=out/"raster-weighted-grid-en.png")
  l("#flowReopenPanel summary").click();l("#flowSaved").set_input_files(gridEvidence);page.get_by_text(gridEvidence.name,exact=True).wait_for();l("#flowRestore").click();l("#flowConfirm").check();l("#flowVerify").click();l("#flowOutcome").wait_for(state="visible")
  assert download(page,"flowEvidence","grid-reopened.json").read_bytes()==gridEvidence.read_bytes()
  l("#flowAuxReference").fill("changed");assert l("#flowEvidence").is_disabled()
  ctx.close();browser.close()
 assert not errors and not external,(errors,external)
 report={"synthetic":r["totals"],"public":{"pixel_values":values.tolist(),"expected":[w1,w2,None],"result":rr["totals"],"scope":"real raster DN, synthetic source total and geometries; independent arithmetic, not population accuracy"},"paired_metrics":vr["metrics"],"grid":gr["downstream_result"]["totals"],"size":sizes,"external":external,"errors":errors,"reopen_byte_equal":True}
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
