"""Actual P12 root, no-pack teaching and polygon session recovery acceptance."""
import json,sys,io,zipfile,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[2]
out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=True)
url=sys.argv[2];chrome=sys.argv[3]
errors=[];external=[]
def download(pg,selector,name):
 with pg.expect_download() as h:pg.locator(selector).click()
 f=out/name;h.value.save_as(f);return f
def open_poly(pg):
 pg.goto(url+"/");pg.get_by_role("button",name="Polygon comparison").click();pg.get_by_role("link",name="Open polygon review",exact=False).click()
 expect(pg.locator("#uploads input[type=file]").first).to_be_visible()
 expect(pg.locator("#message")).to_contain_text("Choose two local polygon sources");wait(pg)
def wait(pg):
 expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
def load(pg,i,p):
 pg.locator("#uploads input[type=file]").nth(i).set_input_files(p);wait(pg)
 pg.get_by_role("button",name="Open layer",exact=True).click();wait(pg)
def enter_note(pg,n):
 expect(pg.locator("#side textarea")).to_be_visible(timeout=60000)
 pg.locator("#side textarea").fill(n)
def project(pg,name):
 pg.locator("#deliver").click();return json.loads(download(pg,"#save",name).read_text())
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=chrome,headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
 c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
 c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
 c.on("page",lambda p:p.on("pageerror",lambda e:errors.append(str(e))))
 if "--polygon-only" not in sys.argv:
  a=c.new_page();a.on("dialog",lambda d:d.accept());a.goto(url+"/");expect(a.locator('[data-case="teaching"]')).to_be_visible();a.screenshot(path=out/"home.png")
  a.locator('[data-case="flensburg"]').click();expect(a.locator("#caseRun")).to_be_disabled();expect(a.locator("#caseHelpLinks")).to_be_visible();a.screenshot(path=out/"no-pack.png")
  a.locator("#caseHelpLinks a").first.click();expect(a.locator('a[href*="Gebaeude_nach_Baujahr_Jahrzehnte"]:visible')).to_be_visible();a.go_back()
  a.locator("#caseHelpLinks a").nth(1).click();expect(a.locator("#caseRun")).to_be_enabled(timeout=30000)
  a.locator("#caseRun").click()
  try:expect(a.locator("#caseStatus")).to_contain_text("Experiment complete",timeout=120000)
  except Exception:
   print("Teaching:",a.locator("#caseStatus").inner_text(),a.locator("#clipStatus").inner_text(),a.locator("#status").inner_text(),flush=True)
   a.screenshot(path=out/"failure.png",full_page=True);raise
  a.locator("#researchChain").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})");a.screenshot(path=out/"teaching-results.png")
  z=download(a,"#rcBundle","teaching.zip")
  with zipfile.ZipFile(z) as ar:
   chain=json.loads(ar.read("chain.json"));print("Teaching totals",chain["support"]["totals"],flush=True);assert chain["support"]["totals"]["published"]==6 and chain["support"]["totals"]["unpublished"]==194
   assert chain["scenario"]["sample"]["reference_scored_n"]==6
  a.locator("#lang").select_option("zh-CN");a.set_viewport_size({"width":390,"height":844});a.locator("#flensburgCase").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})");assert a.evaluate("document.documentElement.scrollWidth<=innerWidth+1");a.screenshot(path=out/"teaching-mobile-zh.png");a.set_viewport_size({"width":1600,"height":1000});a.locator("#lang").select_option("en")
  a.goto(url+"/legacy");expect(a.locator('a.generic-link[href="/generic"]')).to_be_visible()
  c.close()
  c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
  c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
  c.on("page",lambda p:p.on("pageerror",lambda e:errors.append(str(e))))
 a=c.new_page();a.on("dialog",lambda d:d.accept())
 open_poly(a)
 primary=ROOT/"p10-qgis-inputs/nyc-primary.geojson";faces=ROOT/"gis-sensitivity-evidence/browser/osm-buildings.geojson"
 load(a,0,primary);load(a,1,faces);a.locator("#checkSpatial").click();wait(a);enter_note(a,"P12 NYC review A")
 ownerA=a.evaluate("owner");shaA=a.evaluate("view.project.snapshot.sha256")
 btab=c.new_page();btab.on("dialog",lambda d:d.accept());open_poly(btab);btab.locator("#demo").click();wait(btab);enter_note(btab,"P12 synthetic review B")
 assert btab.evaluate("owner")!=ownerA and btab.evaluate("view.project.snapshot.sha256")!=shaA
 for pg,n,expected in [(a,"A","P12 NYC review A"),(btab,"B","P12 synthetic review B")]:
  saved=project(pg,n+"-project.json")
  assert expected in [r["note"] for r in saved["reviews"].values()]
  z=download(pg,"#exportBundle",n+"-review.zip")
  with zipfile.ZipFile(z) as ar:
   pr=json.loads(ar.read("project.json"));assert pr==saved
   assert all(hashlib.sha256(ar.read(k)).hexdigest()==v["sha256"] for k,v in json.loads(ar.read("manifest.json"))["files"].items())
  pg.locator("#compare").click()
 # Reload A with newer unsaved note. Rebind exact saved sources and restore.
 enter_note(a,"P12 NYC unsaved recovered A")
 assert a.evaluate("hasUnsavedReviews()")
 a.reload();expect(a.locator("#message")).to_contain_text("Choose two local polygon sources");wait(a)
 a.locator("#project").set_input_files(out/"A-project.json");wait(a)
 a.locator("#import").click()
 wrong={"name":primary.name,"mimeType":"application/geo+json","buffer":primary.read_bytes()+b" "}
 load(a,0,wrong);load(a,1,faces)
 a.locator("#rebind").click();wait(a)
 assert a.locator("#draftRestore").is_hidden()
 assert a.evaluate("!!stale")
 a.locator("#import").click()
 load(a,0,primary)
 a.locator("#rebind").click();wait(a)
 expect(a.locator("#draftRestore")).to_be_visible(timeout=30000)
 a.locator("#draftRestore").click();wait(a)
 assert "P12 NYC unsaved recovered A" in a.evaluate("Object.values(view.project.reviews).map(x=>x.note)")
 assert a.evaluate("hasUnsavedReviews()");a.screenshot(path=out/"A-restored.png")
 saved=project(a,"A-recovered.json");assert "P12 NYC unsaved recovered A" in [r["note"] for r in saved["reviews"].values()]
 # B still owns its original snapshot and can independently save/reload.
 assert "P12 synthetic review B" in btab.evaluate("Object.values(view.project.reviews).map(x=>x.note)")
 enter_note(btab,"P12 synthetic recovered B")
 btab.reload();expect(btab.locator("#message")).to_contain_text("Choose two local polygon sources");wait(btab);btab.locator("#demo").click();wait(btab)
 expect(btab.locator("#draftRestore")).to_be_visible(timeout=30000)
 btab.locator("#draftRestore").click();wait(btab)
 assert "P12 synthetic recovered B" in btab.evaluate("Object.values(view.project.reviews).map(x=>x.note)")
 btab.screenshot(path=out/"B-restored.png")
 project(btab,"B-recovered.json")
 c.close();b.close()
assert not errors,errors
assert not external,external
print("PASS actual NYC A, synthetic B, wrong hash, exact recovery, independent project and ZIP"+("; root and teaching" if "--polygon-only" not in sys.argv else ""),flush=True)
