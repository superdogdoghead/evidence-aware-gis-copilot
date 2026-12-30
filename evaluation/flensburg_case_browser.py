"""Verify the frozen public case via the real catalog and browser.

Usage: python -B evaluation/flensburg_case_browser.py OUT PACK CHROME
       --url http://127.0.0.1:8831 --baseline-url http://127.0.0.1:8832 --baseline-root BASELINE_CHECKOUT
The server may be started with GIS_COPILOT_PUBLIC_CASE_DIR=PACK.
"""
import argparse,hashlib,io,json,math,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

def digest(raw):return hashlib.sha256(raw).hexdigest()

def main():
 p=argparse.ArgumentParser()
 for k in ("out","pack","chrome"):p.add_argument(k,type=Path)
 p.add_argument("--url",required=True);p.add_argument("--baseline-url",required=True);p.add_argument("--baseline-root",required=True,type=Path)
 args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
 url=args.url;errors=[];external=[];requests=[]
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(args.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  def page():
   c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
   c.route("**/*",lambda r:r.continue_() if any(r.request.url.startswith(x+"/") for x in (url,args.baseline_url)) else (external.append(r.request.url),r.abort()))
   pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.on("request",lambda r:requests.append(r.url));pg.set_default_timeout(10000);return c,pg
  def download(pg,name):
   with pg.expect_download() as h:pg.locator("#rcBundle").click()
   dest=out/name;h.value.save_as(dest);return dest.read_bytes()
  def run(pg,selected=False):
   l=pg.locator;pg.goto(url+"/home");expect(l('[data-case="flensburg"]')).to_be_visible();pg.screenshot(path=out/"home.png")
   l('[data-case="flensburg"]').click();expect(l("#flensburgCase")).to_be_visible();l("#lang").select_option("en")
   expect(l("#caseStatus")).to_contain_text("ready",timeout=20000)
   if selected:
    files=[args.pack/x for x in ("census.zip","residential-footprint-density.tif","sqrt-residential-density.tif")]
    # Same names, sizes, but mutated bytes. No analysis should run.
    source=files[2].read_bytes();tampered=source[:100]+bytes([source[100]^1])+source[101:]
    l("#caseFiles").set_input_files([{"name":f.name,"mimeType":"application/octet-stream","buffer":tampered if f==files[2] else f.read_bytes()} for f in files])
    expect(l("#caseStatus")).to_contain_text("Wrong or modified",timeout=25000)
    assert l("#rcResults").is_hidden() and l("#caseRun").is_disabled()
    l("#caseFiles").set_input_files(files);expect(l("#caseStatus")).to_contain_text("verified",timeout=25000)
   l("#flensburgCase").scroll_into_view_if_needed();pg.screenshot(path=out/("case-selected.png" if selected else "case-ready.png"))
   l("#caseRun").click()
   try:expect(l("#caseStatus")).to_contain_text("Experiment complete",timeout=180000)
   except Exception:
    print("FAILED:",l("#caseStatus").inner_text(),l("#clipStatus").inner_text(),l("#status").inner_text(),l("#rcStatus").inner_text(),flush=True)
    pg.screenshot(path=out/"failure.png",full_page=True);raise
   expect(l("#rcBundle")).to_be_enabled()
   assert l("#rcMaps svg").count()==3
   assert l("#rcMaps rect[data-slot-id]").count()==900
   l("#rcMapMetric").select_option("paired")
   l("#rcChartMetric").select_option("paired")
   l("#rcBars button[data-inspect-id]").first.click();expect(l("#rcCellDetail")).to_be_visible()
   l("#researchChain").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})")
   pg.screenshot(path=out/("case-results-selected.png" if selected else "case-results.png"))
   if not selected:
    l("#lang").select_option("zh-CN")
    l("#researchChain").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})")
    pg.screenshot(path=out/"case-results-zh.png")
    pg.set_viewport_size({"width":390,"height":844});l("#flensburgCase").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})");pg.screenshot(path=out/"case-mobile.png");assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    pg.set_viewport_size({"width":1600,"height":1000});l("#lang").select_option("en")
   return download(pg,"selected.zip" if selected else "local.zip")
  def manual_baseline():
   c,pg=page();l=pg.locator;pg.goto(args.baseline_url+"/home");l('[data-task="guided-cross-scale"]').click();l("#lang").select_option("en")
   l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]");l("#clipBoundsPreset").click();l("#clipFile").set_input_files(args.pack/"census.zip")
   l("#clipMember").wait_for(state="visible");l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_100m-Gitter.csv")
   l("#clipConfirm").check();l("#clipRun").click();expect(l("#clipStatus")).to_contain_text("141 /",timeout=120000)
   l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#crossScalePanel").wait_for()
   l("#csPreset").click();l("#csIndicator").fill("Buildings constructed before 1919");l("#csUnit").fill("buildings");l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis Zensus 2022 published grid")
   l("#csClipOpen").click();l("#clipBoundsPreset").click();l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_1km-Gitter.csv")
   l("#clipConfirm").check();l("#clipRun").click();expect(l("#clipStatus")).to_contain_text("3 /",timeout=120000)
   profile="expanded residential tags" if (args.pack/"residential-footprint-density.tif").stat().st_size==1568 else "residential tags"
   for i,w in enumerate(("residential-footprint-density.tif","sqrt-residential-density.tif")):
    l("#csWeightFile").set_input_files(args.pack/w);expect(l("#csWeightBand option")).to_have_count(1,timeout=60000)
    l("#csWeightUnit").fill("relative density");l("#csWeightReference").fill(["OSM mapped footprint density, "+profile+", Dec 29 2026, predeclared","Square root of the same OSM density, "+profile+", deterministic transform, no fitting"][i])
    l("#csWeightConfirm").check();l("#csConfirm").check();l("#csRun").click();expect(l("#csBundle")).to_be_enabled(timeout=60000)
    if i==0:l("#rcPin").click()
   l("#rcSensitivity").check();l("#rcCompare").click();expect(l("#rcBundle")).to_be_enabled(timeout=120000)
   result=download(pg,"manual-baseline.zip");c.close();return result
  c,pg=page();raw=run(pg);assert download(pg,"repeat.zip")==raw;c.close()
  c,pg=page();raw2=run(pg,True);assert raw2==raw;c.close()
  manual_baseline();b.close()
 with zipfile.ZipFile(out/"manual-baseline.zip") as old,zipfile.ZipFile(out/"local.zip") as new:
  oldchain=json.loads(old.read("chain.json"));newchain=json.loads(new.read("chain.json"))
  assert oldchain==newchain,"existing chain evidence changed"
  assert newchain["support"]["totals"]["published"]==141 and newchain["support"]["totals"]["unpublished"]==159
  assert newchain["scenario"]["sample"]["reference_scored_n"]==141
  metrics=[m["reference_metrics"] for m in newchain["scenario"]["models"]]
  assert math.isclose(metrics[0]["mae"],2.560959,rel_tol=1e-5)
  assert all(math.isfinite(m["mae"]) for m in metrics)
  # Verify that raw original ZIP / TIFF files are never included.
  originals={digest(f.read_bytes()) for f in args.pack.iterdir() if f.is_file()}
  for n in new.namelist():
   assert not n.lower().endswith((".tif",".tiff"))
   if n.lower().endswith(".zip"):
    assert n in ("parents/A.zip","parents/B.zip")
    with zipfile.ZipFile(io.BytesIO(new.read(n))) as inner:
     assert not any(x.lower().endswith((".zip",".tif",".tiff")) for x in inner.namelist())
     for m in inner.namelist():assert digest(inner.read(m)) not in originals
 from interactive_workspace_browser import verified_provenance_only
 assert verified_provenance_only(out/"manual-baseline.zip",out/"local.zip",args.baseline_root.resolve(),{"inspector_bridge.py","generic_workspace.py","generic_sessions.py","generic_polygon_bundle.py","generic_qgis_project.py","generic_version_review.py","generic_evidence_reception.py"})==["generic_evidence_reception.py","generic_polygon_bundle.py","generic_qgis_project.py","generic_sessions.py","generic_version_review.py","generic_workspace.py","inspector_bridge.py"]
 assert not errors and not external,(errors,external)
 report={"chain_sha256":newchain["sha256"],"bundle_sha256":digest(raw),"prior_chain_exact":True,
         "two_fresh_sessions_and_repeat_bundle_bytes_exact":True,"wrong_same_name_rejected":True,
         "original_source_requests":sum("/api/public-case/file/" in x for x in requests),
         "external_requests":len(external),"js_errors":errors,"metrics":metrics,"support":newchain["support"]["totals"]}
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2),flush=True)
if __name__=="__main__":main()

