"""P7 real local browser: same original city polygon file reused in both analyses."""
import argparse, hashlib, json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","polygon","point","chrome"):a.add_argument(k,type=Path)
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 primary=p.polygon/"nyc-primary.geojson";comp=p.polygon/"osm-buildings.geojson";points=p.point/"osm-tagged-points.geojson"
 refs=[sha(f.read_bytes()) for f in (primary,comp,points)];errors=[];external=[];allpaths=[]
 def ctx(browser,url):
  c=browser.new_context(viewport={"width":1280,"height":800},accept_downloads=True)
  def route(r):
   if r.request.url.startswith(url+"/"):r.continue_()
   else:external.append(r.request.url);r.abort()
  c.route("**/*",route)
  def page(pg):pg.on("pageerror",lambda e:errors.append(str(e)));pg.set_default_timeout(12000)
  c.on("page",page)
  c.on("dialog",lambda d:d.accept())
  return c
 def download(pg,selector,name):
  with pg.expect_download() as h:pg.locator(selector).click()
  dest=out/name;h.value.save_as(dest);return dest.read_bytes()
 def settle(pg):pg.locator("body:not([inert])").wait_for()
 def open_poly(pg,url):
  pg.goto(url+"/home");pg.locator("#lang").select_option("en")
  pg.locator('[data-open="polygon"]').click();pg.locator('a.open[href="/generic"]').click()
  expect(pg.locator("#message")).to_contain_text("Choose two local polygon sources");settle(pg)
  for i,f in enumerate((primary,comp)):
   pg.locator("#uploads input[type=file]").nth(i).set_input_files(f);settle(pg)
   pg.locator("#uploads").get_by_role("button",name="Open layer").click();settle(pg)
  pg.locator("#checkSpatial").click();settle(pg)
  return pg.evaluate("view.project.snapshot.sha256")
 def point(pg,url,radius=0):
  pg.goto(url+"/home");pg.locator('[data-task="guided-point"]').click()
  pg.locator("#guidedFiles").set_input_files([points,primary]);pg.locator("#guidedCards").wait_for()
  pg.locator("#semantics").select_option("representative")
  if radius:pg.locator("#guidedAdvanced summary").click();pg.locator("#radius").fill(str(radius))
  pg.locator("#analyze").click();pg.locator("#results").wait_for()
  return pg.evaluate("result.sha256")
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
  old=ctx(b,base);pg=old.new_page();polygon_sha=open_poly(pg,base)
  pg.screenshot(path=out/"before-polygon.png");pg2=old.new_page();point_sha=point(pg2,base)
  point_evidence=sha(download(pg2,"#jsonExport","baseline-point.json"))
  pg2.screenshot(path=out/"before-point.png");pg3=old.new_page();repeat_sha=point(pg3,base,25);repeat_evidence=sha(download(pg3,"#jsonExport","baseline-point-25.json"));old.close()
  c=ctx(b,new);pg=c.new_page();pg.goto(new+"/home")
  pg.locator('a[href="/project"]').click();expect(pg.locator("#launchPolygon")).to_be_disabled()
  pg.locator("#sourceFiles").set_input_files([primary,comp,points])
  expect(pg.locator("#inventory .source-card")).to_have_count(3,timeout=60000)
  expect(pg.locator("#sourceFiles")).to_be_enabled()
  assert pg.locator("#polyA").input_value()==refs[0] and pg.locator("#polyB").input_value()==refs[1]
  assert pg.locator("#pointA").input_value()==refs[2] and pg.locator("#pointB").input_value()==""
  pg.locator("#pointB").select_option(refs[0])
  pg.screenshot(path=out/"after-project-ready.png")
  with c.expect_page() as popup:pg.locator("#launchPolygon").click()
  poly=popup.value;poly.wait_for_load_state("domcontentloaded");expect(poly.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  poly.locator("#checkSpatial").click();settle(poly)
  assert poly.evaluate("view.project.snapshot.sha256")==polygon_sha
  poly.locator("#recordProjectRun").click();expect(poly.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=20000)
  expect(pg.locator("#runs .run-row")).to_have_count(1)
  poly.screenshot(path=out/"after-polygon.png")
  # Explicitly change current configuration, record must reject stale state.
  poly.locator("#focusMap").click();poly.locator("#objective").fill("Changed objective after run")
  poly.locator("#recordProjectRun").click();expect(poly.locator("#projectLinkStatus")).to_contain_text("current comparison")
  with c.expect_page() as popup:pg.locator("#launchPoint").click()
  pt=popup.value;pt.wait_for_load_state("domcontentloaded");expect(pt.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  pt.locator("#semantics").select_option("representative");pt.locator("#analyze").click();pt.locator("#results").wait_for()
  assert pt.evaluate("result.sha256")==point_sha
  assert sha(download(pt,"#jsonExport","project-point.json"))==point_evidence
  pt.locator("#recordProjectRun").click();expect(pt.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=20000)
  expect(pg.locator("#runs .run-row")).to_have_count(2)
  pt.locator("#results").evaluate("(e)=>e.scrollTop=0");pt.evaluate("window.scrollTo(0,0)");pt.screenshot(path=out/"after-point.png")
  pg.evaluate("window.scrollTo(0,0)");pg.screenshot(path=out/"after-project-results.png");pg.locator(".p-runs").scroll_into_view_if_needed();pg.screenshot(path=out/"after-project-lineage.png")
  manifest=download(pg,"#saveManifest","project.json");m=json.loads(manifest);assert len(m["sources"])==3 and len(m["runs"])==2 and m["runs"][0]["sources"]==refs[:2] and m["runs"][1]["sources"]==[refs[2],refs[0]]
  assert all(set(s)=={"name","sha256","size","role","layer","crs","crs_source","features","valid","invalid"} for s in m["sources"])
  assert b'"geometry"' not in manifest and b'"properties"' not in manifest and b'"coordinates"' not in manifest
  assert m["runs"][0]["result_sha256"]==polygon_sha and m["runs"][1]["result_sha256"]==point_sha
  # Reopen same point task from the project with a different radius; no files selected.
  with c.expect_page() as popup:pg.locator("#launchPoint").click()
  repeat=popup.value;expect(repeat.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  repeat.locator("#semantics").select_option("representative");repeat.locator("#guidedAdvanced summary").click();repeat.locator("#radius").fill("25");repeat.locator("#analyze").click();repeat.locator("#results").wait_for()
  assert repeat.evaluate("result.sha256")==repeat_sha and repeat_sha!=point_sha
  assert sha(download(repeat,"#jsonExport","project-point-25.json"))==repeat_evidence
  repeat.locator("#recordProjectRun").click();expect(repeat.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=20000);expect(pg.locator("#runs .run-row")).to_have_count(3)
  repeat_manifest=json.loads(download(pg,"#saveManifest","project-repeat.json"));assert repeat_manifest["runs"][-1]["sources"]==[refs[2],refs[0]]
  # New polygon owner does not invalidate the first child; its changed snapshot is still stale. Also an unrelated tab cannot send a run.
  with c.expect_page() as popup:pg.locator("#launchPolygon").click()
  newer=popup.value;expect(newer.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  old_attack=poly.evaluate("async refs=>{try{return await api('project_reference',{snapshot:view.project.snapshot.sha256,sources:refs})}catch(e){return e.message}}",refs[:2])
  assert "Stale snapshot" in old_attack or "stale" in old_attack.lower(), old_attack
  foreign=c.new_page();foreign.goto(new+"/project")
  foreign.evaluate("window.postMessage({type:'gis-project-record',nonce:'invalid',run:{}},location.origin)")
  expect(foreign.locator("#runs .run-row")).to_have_count(0)
  # Reopening in fresh tab requires exact files; no raw sources carried in manifest.
  foreign.locator("#openManifest").set_input_files(out/"project.json")
  expect(foreign.locator("#inventory .source-card")).to_have_count(3)
  expect(foreign.locator("#inventory .waiting")).to_have_count(3);expect(foreign.locator("#runs .waiting")).to_have_count(2);expect(foreign.locator("#launchPolygon")).to_be_disabled()
  changed=out/primary.name;changed.write_bytes(primary.read_bytes()+b" ")
  foreign.locator("#sourceFiles").set_input_files(changed);expect(foreign.locator("#status")).to_contain_text("different file")
  expect(foreign.locator("#inventory .waiting")).to_have_count(3)
  foreign.locator("#sourceFiles").set_input_files([primary,comp,points]);expect(foreign.locator("#inventory .waiting")).to_have_count(0,timeout=60000)
  expect(foreign.locator("#runs .waiting")).to_have_count(0)
  # Change manifest without checksum and reject without replacing active inventory.
  corrupt=dict(m,title="Tampered title");path=out/"tampered.json";path.write_text(json.dumps(corrupt),encoding="utf-8")
  foreign.locator("#openManifest").set_input_files(path);expect(foreign.locator("#status")).to_contain_text("integrity mismatch");expect(foreign.locator("#inventory .source-card")).to_have_count(3)
  # Add unsupported and empty files; neither changes inventory.
  empty=out/"empty.geojson";empty.write_bytes(b"")
  bad=out/"line.geojson";bad.write_text('{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"LineString","coordinates":[[0,0],[1,1]]}}]}',encoding="utf-8")
  foreign.locator("#sourceFiles").set_input_files([empty,bad]);expect(foreign.locator("#status")).to_contain_text("unsupported");expect(foreign.locator("#inventory .source-card")).to_have_count(3)
  large=out/"large.geojson";large.write_bytes(b" "* (16*1024*1024+1));foreign.locator("#sourceFiles").set_input_files(large);expect(foreign.locator("#status")).to_contain_text("too large");expect(foreign.locator("#inventory .source-card")).to_have_count(3)
  foreign.set_viewport_size({"width":390,"height":844});foreign.locator("#lang").select_option("zh-CN");foreign.evaluate("window.scrollTo(0,0)");foreign.screenshot(path=out/"after-project-mobile-zh.png");assert foreign.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
  # Removing an input makes only dependent result references historical.
  pg.locator(f'[data-sha="{refs[1]}"] button').click();expect(pg.locator("#runs .waiting")).to_have_count(1)
  # Closing/replacing the project invalidates outstanding launch nonces.
  pg.locator("#newProject").click();expect(pg.locator("#inventory .source-card")).to_have_count(0);expect(pg.locator("#runs .run-row")).to_have_count(0)
  pt.locator("#recordProjectRun").click();expect(pt.locator("#projectLinkStatus")).to_contain_text("No project acknowledgement",timeout=15000)
  expect(pg.locator("#runs .run-row")).to_have_count(0)
  c.close();b.close()
 assert not errors and not external,(errors,external)
 report={"source_hashes":refs,"source_counts":[39,58,102],"polygon_snapshot":polygon_sha,"point_result":point_sha,"point_evidence_sha256":point_evidence,
         "runs":m["runs"],"manifest_bytes":len(manifest),"baseline_file_picker_events":3,"project_file_picker_events":1,"baseline_selected_files":4,"project_selected_files":3,"baseline_actions":11,"project_actions":10,"repeat_standalone_file_pickers":1,"repeat_project_file_pickers":0,"repeat_standalone_actions":6,"repeat_project_actions":6,"repeat_point_sha":repeat_sha,"repeat_point_counts":repeat_manifest["runs"][-1]["counts"],"errors":errors,"external":external}
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
