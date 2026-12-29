"""Actual Chrome validation of public held-out Census and connected synthetic grid flow."""
import argparse,csv,hashlib,json,math,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from pyproj import CRS,Transformer
from shapely.geometry import shape
from shapely.ops import transform
from guided_point_browser import serve
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"tests"))
from test_grid_allocation_workflow import inputs

def main():
 p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("census",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);data=a.census.resolve()
 source=data/"source.geojson";target=data/"target-holdout.geojson";obs=data/"observations.csv"
 rawsrc=json.loads(source.read_text(encoding="utf-8"));rawtgt=json.loads(target.read_text(encoding="utf-8"));observed={r["id"]:float(r["observed"]) for r in csv.DictReader(obs.open(encoding="utf-8"))}
 assert len(rawsrc["features"])==7 and len(rawtgt["features"])==4 and sum(f["properties"]["POP100"] for f in rawsrc["features"])==15330
 assert all("POP100" not in f["properties"] for f in rawtgt["features"])
 errors=[];external=[];sizes={}
 with serve(ROOT,out) as url,sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
  def start(route,width=1600,lang="en"):
   ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
   ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/home")
   if route=="/area-allocation":
    page.locator('[data-open="allocation"]').click();page.locator(f'a.open[href="{route}"]').first.click()
   else:page.locator('.guided-card[data-task="guided-grid"]').click()
   page.wait_for_load_state("networkidle");page.locator("#lang").select_option(lang);return ctx,page
  def download(page,id,fn):
   with page.expect_download() as h:page.locator("#"+id).click()
   path=out/fn;h.value.save_as(path);return path
  def form(page,file,field="feature_id",unit="people"):
   l=page.locator;l("#observationValidation summary").first.click();l("#validationFile").set_input_files(file);page.get_by_text(file.name,exact=True).wait_for()
   l("#validationTargetId").select_option(field)
   if l("#validationEstimateUnit").get_attribute("readonly") is None:l("#validationEstimateUnit").fill(unit)
   l("#validationObsUnit").fill(unit);l("#validationEstimateDate").fill("2020");l("#validationObsDate").fill("2020");l("#validationReference").fill("Census 2020 POP100; same-source support, withheld target values" if file==obs else "Synthetic held-out test")
   l("#validationRelationship").select_option("same_source");assert l("#validationRun").is_disabled();l("#validationConfirm").check();assert l("#validationRun").is_enabled()
  def size(page,label):
   info=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})");sizes[label]=info;assert info["scrollWidth"]<=info["width"]+1,(label,info)
  ctx,page=start("/area-allocation",lang="zh-CN");l=page.locator
  l("#source").set_input_files(source);page.get_by_text(source.name,exact=True).wait_for();l("#source").wait_for(state="visible");l("#field").select_option("POP100")
  l("#target").set_input_files(target);page.get_by_text(target.name,exact=True).wait_for();l("#confirm").check();l("#analyze").click();l("#results").wait_for(state="visible")
  # Real browser output and independent brute-force calculation in its advertised CRS.
  af=download(page,"jsonExport","area-output.json");area=json.loads(af.read_text(encoding="utf-8"))["result"]
  form(page,obs,"property:GEOID");l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  ef=download(page,"validationJSON","census-validation.json");e=json.loads(ef.read_text(encoding="utf-8"));m=e["metrics"];assert m["scored"]==4 and e["config"]["relationship"]=="same_source"
  conv=Transformer.from_crs("EPSG:4326",CRS.from_user_input(e["area_crs"]),always_xy=True).transform
  sg=[(transform(conv,shape(f["geometry"])),f["properties"]["POP100"]) for f in rawsrc["features"]]
  estimates={f["id"]:sum(v*s.intersection(transform(conv,shape(f["geometry"]))).area/s.area for s,v in sg) for f in rawtgt["features"]}
  errors_ind=[estimates[k]-v for k,v in observed.items()]
  independent={"mae":sum(map(abs,errors_ind))/4,"rmse":math.sqrt(sum(v*v for v in errors_ind)/4),"bias":sum(errors_ind)/4,
               "max_absolute_relative_error":max(abs(estimates[k]-v)/v for k,v in observed.items())}
  for k,v in independent.items():assert math.isclose(m[k],v,rel_tol=1e-8,abs_tol=1e-6),(k,m[k],v)
  assert math.isclose(m["mae"],175.27173539849,abs_tol=1e-5)
  assert math.isclose(area["totals"]["allocated_total"],5773.609556415789,abs_tol=1e-5) and math.isclose(area["totals"]["residual_total"],9556.390443584212,abs_tol=1e-5)
  gf=download(page,"validationGeo","census-error.geojson");cf=download(page,"validationCSV","census-validation.csv")
  assert len(json.loads(gf.read_text(encoding="utf-8"))["features"])==4 and len(list(csv.DictReader(cf.open(encoding="utf-8"))))==4
  assert e["observation_raw_sha256"]==hashlib.sha256(obs.read_bytes()).hexdigest()
  assert e["allocation_sha256"]==area["sha256"]
  l("#validationMapDock").scroll_into_view_if_needed();page.screenshot(path=out/"census-map-zh.png")
  l("#validationRows tr").first.click();assert l("#validationSelected").is_visible()
  l("#validationMapBack").click();assert l("#map").is_visible() and l("#validationMapDock").is_hidden();l("#validationShowMap").click();assert l("#validationMap").is_visible() and l("#map").is_hidden()
  l("#validationObsUnit").fill("kg");assert l("#validationResults").is_hidden() and l("#validationJSON").is_disabled()
  l("#validationConfirm").check();l("#validationRun").click();page.get_by_text("Unit mismatch",exact=False).wait_for();assert l("#validationResults").is_hidden()
  l("#validationObsUnit").fill("people");l("#validationConfirm").check();l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  l("#observationValidation details summary").first.click();l("#validationSaved").set_input_files(ef);page.get_by_text(ef.name,exact=True).wait_for();l("#validationRestore").click();l("#validationConfirm").check();l("#validationVerify").click();l("#validationResults").wait_for(state="visible")
  assert download(page,"validationJSON","census-reopened.json").read_bytes()==ef.read_bytes()
  l("#validationCoverage").fill("99");assert l("#validationJSON").is_disabled();l("#validationConfirm").check();l("#validationVerify").click();page.get_by_text("Saved validation differs",exact=False).wait_for()
  l("#validationRestore").click();l("#validationConfirm").check();l("#validationVerify").click();l("#validationResults").wait_for(state="visible")
  page.set_viewport_size({"width":390,"height":844});size(page,"real-390-zh");l("#validationResults").scroll_into_view_if_needed();page.screenshot(path=out/"census-mobile-zh.png")
  l("#sourceCrs").fill("EPSG:3857");assert l("#validationJSON").is_disabled() and l("#observationValidation").is_hidden()
  ctx.close()
  # Direct connected grid handoff, no export or reupload of the checked allocation.
  g=inputs();f=out/"grid.geojson";t=out/"target.geojson";o=out/"grid-obs.csv";f.write_text(g["grid_raw"],encoding="utf-8");t.write_text(g["target_raw"],encoding="utf-8");o.write_text("id,observed\nT1,40\n",encoding="utf-8")
  ctx,page=start("/grid-support?workflow=1");l=page.locator;l("#source").set_input_files(f);page.get_by_text(f.name,exact=True).wait_for()
  for id,k in (("crs","crs"),("size","size_m"),("originX","origin_x"),("originY","origin_y"),("metadata","metadata_reference")):l("#"+id).fill(g["grid_config"][k])
  l("#position").select_option("center");l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible")
  l("#flowStart").click();l("#flowTarget").set_input_files(t);page.get_by_text(t.name,exact=True).wait_for();l("#flowField").select_option("people");l("#flowUnit").fill("people");l("#flowMethod").select_option("uniform");l("#flowConfirm").check();l("#flowRun").click();l("#flowOutcome").wait_for(state="visible")
  form(page,o);l("#validationRun").click();l("#validationResults").wait_for(state="visible");s=json.loads(download(page,"validationJSON","grid-validation.json").read_text(encoding="utf-8"))
  assert s["metrics"]["scored"]==1 and math.isclose(s["metrics"]["mae"],5,abs_tol=1e-5)
  l("#validationResults").scroll_into_view_if_needed();page.screenshot(path=out/"grid-validation-en.png")
  l("#flowUnit").fill("other");assert l("#observationValidation").is_hidden() and l("#validationJSON").is_disabled()
  ctx.close();browser.close()
 assert not errors and not external,(errors,external)
 report={"census":{"metrics":m,"independent":independent,"counts":e["counts"],"actual_totals":area["totals"],"observations":observed,"predicted":estimates,
  "source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"holdout_sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"observation_sha256":e["observation_raw_sha256"],"area_crs":e["area_crs"],"reopen_byte_equal":True,"unit_conflict_blocked":True,"settings_change_locked":True,"source_change_locked":True},
 "grid":{"metrics":s["metrics"],"direct_handoff":True,"source_change_locked":True},"viewport":sizes,"external_requests":external,"browser_errors":errors,"scope":"Real 2020 US Census same-source held-out targets; not independent external generalization. Synthetic grid integration."}
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
