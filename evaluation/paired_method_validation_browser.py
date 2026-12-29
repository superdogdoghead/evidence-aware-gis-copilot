"""Actual Chrome paired method validation: public Census + public footprint count grid.
The density index is a stipulated sensitivity scenario; no target observation fitting.
"""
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
 p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("public",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);data=a.public.resolve()
 source=data/"source.geojson";target=data/"target-holdout.geojson";aux=data/"aux-count-grid.geojson";obs=data/"observations.csv"
 rawsrc=json.loads(source.read_text(encoding="utf-8"));rawtgt=json.loads(target.read_text(encoding="utf-8"));rawaux=json.loads(aux.read_text(encoding="utf-8"))
 observed={r["id"]:float(r["observed"]) for r in csv.DictReader(obs.open(encoding="utf-8"))}
 assert len(rawsrc["features"])==7 and len(rawtgt["features"])==4 and len(rawaux["features"])==6 and all("POP100" not in f["properties"] for f in rawtgt["features"])
 errors=[];external=[];sizes={}
 with serve(ROOT,out) as url,sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
  def start(route,width=1600,lang="en"):
   ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
   ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/home")
   if route=="/ancillary-area":page.locator('[data-open="weighted"]').click();page.locator('a.open[href="/ancillary-area"]').click()
   else:page.locator('.guided-card[data-task="guided-grid"]').click()
   page.wait_for_load_state("networkidle");page.locator("#lang").select_option(lang);return ctx,page
  def download(page,id,fn):
   with page.expect_download() as h:page.locator("#"+id).click()
   path=out/fn;h.value.save_as(path);return path
  def form(page,file,field="feature_id",period="2020",minimum="100"):
   l=page.locator;l("#observationValidation summary").first.click();l("#validationFile").set_input_files(file);page.get_by_text(file.name,exact=True).wait_for()
   l("#validationTargetId").select_option(field);assert l("#validationVariant").input_value()=="both"
   l("#validationObsUnit").fill("people");l("#validationEstimateDate").fill(period);l("#validationObsDate").fill(period)
   l("#validationReference").fill("Census 2020 POP100 same-source held-out targets; not external validation" if file==obs else "Synthetic held-out test")
   l("#validationRelationship").select_option("same_source");l("#validationCoverage").fill(minimum)
   assert l("#validationRun").is_disabled();l("#validationConfirm").check();assert l("#validationRun").is_enabled()
  def size(page,label):
   info=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})");sizes[label]=info;assert info["scrollWidth"]<=info["width"]+1,(label,info)
  ctx,page=start("/ancillary-area",lang="zh-CN");l=page.locator
  for id,path in (("source",source),("target",target),("ancillary",aux)):
   l("#"+id).set_input_files(path);page.get_by_text(path.name,exact=True).wait_for()
  for id,val in (("field","POP100"),("mode","density"),("weightField","relative_density_index"),("coverage","complete_classification")):l("#"+id).select_option(val)
  l("#unit").fill("people");l("#weightUnit").fill("relative index");l("#reference").fill("NYC OTI current building record intersection counts per six grid rectangles; 1+count stipulated as relative index, no POP100 fitting; 2020 mismatch, sensitivity only")
  l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible")
  orig=json.loads(download(page,"evidence","baseline-pair.json").read_text(encoding="utf-8"))
  form(page,obs,"property:GEOID");l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  ef=download(page,"validationJSON","paired-observed.json");r=json.loads(ef.read_text(encoding="utf-8"))
  assert r["metrics"]["uniform"]["scored"]==r["metrics"]["auxiliary"]["scored"]==4 and r["has_observations"]
  assert r["allocation_sha256"]==orig["sha256"] and r["uniform_baseline_sha256"]==orig["metadata"]["baseline_sha256"]
  conv=Transformer.from_crs("EPSG:4326",CRS.from_user_input(r["area_crs"]),always_xy=True).transform
  sg=[(transform(conv,shape(f["geometry"])),f["properties"]["POP100"]) for f in rawsrc["features"]]
  tg=[(f["id"],transform(conv,shape(f["geometry"]))) for f in rawtgt["features"]]
  ag=[(transform(conv,shape(f["geometry"])),f["properties"]["relative_density_index"]) for f in rawaux["features"]]
  estimates={k:{"uniform":0.0,"auxiliary":0.0} for k,t in tg}
  for s,v in sg:
   denominator=sum(d*s.intersection(g).area for g,d in ag);assert denominator>0
   for k,t in tg:
    inter=s.intersection(t)
    estimates[k]["uniform"]+=v*inter.area/s.area
    estimates[k]["auxiliary"]+=v*sum(d*inter.intersection(g).area for g,d in ag)/denominator
  for row in r["rows"]:
   for variant in ("uniform","auxiliary"):assert math.isclose(row["models"][variant]["estimate"],estimates[row["stable_id"]][variant],abs_tol=1e-5,rel_tol=1e-8)
  independent={}
  for k in ("uniform","auxiliary"):
   e=[estimates[id][k]-obsval for id,obsval in observed.items()]
   independent[k]={"mae":sum(map(abs,e))/4,"rmse":math.sqrt(sum(v*v for v in e)/4),"bias":sum(e)/4,"mean_absolute_relative_error":sum(abs(estimates[id][k]-actual)/actual for id,actual in observed.items())/4}
   for metric,value in independent[k].items():assert math.isclose(r["metrics"][k][metric],value,abs_tol=1e-5,rel_tol=1e-8)
   assert math.isclose(r["balance"][k]["allocated"],sum(x[k] for x in estimates.values()),abs_tol=1e-5)
   assert math.isclose(r["balance"][k]["allocated"]+r["balance"][k]["residual"],15330,abs_tol=1e-5)
  geo=json.loads(download(page,"validationGeo","paired-errors.geojson").read_text(encoding="utf-8"));rows=list(csv.DictReader(download(page,"validationCSV","paired-errors.csv").open(encoding="utf-8")))
  assert len(geo["features"])==len(rows)==4 and all(x["validation_sha256"]==r["sha256"] for x in rows)
  l("#validationMapView").select_option("difference");l("#validationMapDock").scroll_into_view_if_needed();page.screenshot(path=out/"public-difference-zh.png")
  l("#validationMapView").select_option("uniform_error");legend=l("#validationLegend").inner_text();page.screenshot(path=out/"public-uniform-zh.png")
  l("#validationMapView").select_option("auxiliary_error");assert l("#validationLegend").inner_text()==legend;page.screenshot(path=out/"public-auxiliary-zh.png")
  l("#validationRows tr").first.click();assert l("#validationSelected").is_visible()
  l("#observationValidation details summary").first.click();l("#validationSaved").set_input_files(ef);page.get_by_text(ef.name,exact=True).wait_for();l("#validationRestore").click();l("#validationConfirm").check();l("#validationVerify").click();l("#validationResults").wait_for(state="visible")
  assert download(page,"validationJSON","paired-reopened.json").read_bytes()==ef.read_bytes()
  l("#validationNoObs").check();assert l("#validationJSON").is_disabled();l("#validationConfirm").check();l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  n=json.loads(download(page,"validationJSON","numeric-only.json").read_text(encoding="utf-8"));assert not n["has_observations"] and n["metrics"]["uniform"]["mae"] is None and n["metrics"]["auxiliary"]["mae"] is None and n["counts"]["numeric_only"]==4
  assert l("#validationMapView").input_value()=="difference" and l('#validationMapView option[value="uniform_error"]').is_disabled()
  l("#validationMapDock").scroll_into_view_if_needed();page.screenshot(path=out/"public-numeric-only-zh.png")
  page.set_viewport_size({"width":390,"height":844});size(page,"public-390-zh");page.screenshot(path=out/"public-mobile-zh.png")
  l("#reference").fill("changed");assert l("#validationJSON").is_disabled() and l("#observationValidation").is_hidden();ctx.close()
  # Existing connected grid + auxiliary model, direct paired handoff.
  p=inputs(single=True);targetdoc=json.loads(p["target_raw"]);targetdoc["features"][0]["id"]="aux";targetdoc["features"][0]["properties"]={}
  f=out/"grid.geojson";t=out/"target-grid.geojson";u=out/"aux-grid.geojson";o=out/"grid-observed.csv"
  f.write_text(p["grid_raw"],encoding="utf-8");t.write_text(p["target_raw"],encoding="utf-8");u.write_text(json.dumps(targetdoc),encoding="utf-8");o.write_text("id,observed\nT1,90\n",encoding="utf-8")
  ctx,page=start("/grid-support?workflow=1");l=page.locator;l("#source").set_input_files(f);page.get_by_text(f.name,exact=True).wait_for()
  for id,k in (("crs","crs"),("size","size_m"),("originX","origin_x"),("originY","origin_y"),("metadata","metadata_reference")):l("#"+id).fill(p["grid_config"][k])
  l("#position").select_option("center");l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");l("#flowStart").click();l("#flowTarget").set_input_files(t);page.get_by_text(t.name,exact=True).wait_for();l("#flowField").select_option("people");l("#flowUnit").fill("people");l("#flowMethod").select_option("auxiliary")
  l("#flowAux").set_input_files(u);page.get_by_text(u.name,exact=True).wait_for();l("#flowWeightMode").select_option("mask");l("#flowCoverage").select_option("documented_outside_zero");l("#flowAuxReference").fill("Synthetic explicit mask assumption")
  l("#flowConfirm").check();l("#flowRun").click();l("#flowOutcome").wait_for(state="visible");form(page,o,minimum="99.99");l("#validationRun").click();l("#validationResults").wait_for(state="visible")
  g=json.loads(download(page,"validationJSON","grid-paired.json").read_text(encoding="utf-8"));assert g["metrics"]["uniform"]["scored"]==g["metrics"]["auxiliary"]["scored"]==1
  assert math.isclose(g["metrics"]["uniform"]["mae"],40,abs_tol=1e-5) and math.isclose(g["metrics"]["auxiliary"]["mae"],10,abs_tol=1e-5)
  l("#validationMapView").select_option("difference");l("#validationMapDock").scroll_into_view_if_needed();page.screenshot(path=out/"grid-paired-en.png")
  l("#flowUnit").fill("changed");assert l("#validationJSON").is_disabled() and l("#observationValidation").is_hidden();ctx.close();browser.close()
 assert not errors and not external,(errors,external)
 report={"public":{"metrics":r["metrics"],"independent":independent,"counts":r["counts"],"availability":r["availability"],"balance":r["balance"],"estimates":estimates,
  "pair_sample_sha256":r["pair_sample_sha256"],"pair_ids":[x["stable_id"] for x in r["pair_sample"]],"input_hashes":{x:hashlib.sha256(path.read_bytes()).hexdigest() for x,path in (("source",source),("target",target),("auxiliary",aux),("observations",obs))},
  "numeric_only_has_no_error":True,"reopen_byte_equal":True,"shared_error_scale":True,"changed_input_locked":True,"auxiliary_counts":[x["properties"]["building_record_intersections"] for x in rawaux["features"]]},
 "grid":{"metrics":g["metrics"],"balance":g["balance"],"direct_handoff":True,"changed_input_locked":True},"viewport":sizes,"external_requests":external,"browser_errors":errors,
 "scope":"Real 2020 Census same-source withheld target counts, current NYC footprint intersection counts as stipulated 1+count relative density; not independent generalization or calibrated weights."}
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
