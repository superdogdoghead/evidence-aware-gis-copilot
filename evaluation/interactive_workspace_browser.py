"""P5/P6 same task visual and numerical regression, offline actual Chromium.

NYC polygon and point data are existing public fixtures; the grid path uses the
exact representative synthetic 8-cell fixture from test_research_chain.
"""
import argparse, base64, hashlib, json, zipfile, sys, io
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from test_grid_cross_scale import D
from test_controlled_grid_benchmark import raster

def digest(raw):return hashlib.sha256(raw).hexdigest()

def verified_provenance_only(before, after, baseline, allowed=None):
 """Allow only exact, independently verified source-code provenance updates."""
 if allowed is None:allowed={"generic_workspace.py","inspector_bridge.py"}
 def checked(raw):
  z=zipfile.ZipFile(io.BytesIO(raw));m=json.loads(z.read("manifest.json"))
  for name,info in m["artifacts"].items():
   assert len(z.read(name))==info["bytes"] and digest(z.read(name))==info["sha256"]
  return z,m
 with zipfile.ZipFile(before) as a,zipfile.ZipFile(after) as b:
  assert a.namelist()==b.namelist()
  am,bm=json.loads(a.read("manifest.json")),json.loads(b.read("manifest.json"))
  for z,m in ((a,am),(b,bm)):
   for n,info in m["artifacts"].items():
    assert len(z.read(n))==info["bytes"] and digest(z.read(n))==info["sha256"]
  for n in a.namelist():
   if n=="manifest.json":continue
   if n not in ("parents/A.zip","parents/B.zip"):assert a.read(n)==b.read(n),n;continue
   x,xm=checked(a.read(n));y,ym=checked(b.read(n))
   with x,y:
    assert x.namelist()==y.namelist()
    for member in x.namelist():
     if member!="manifest.json":assert x.read(member)==y.read(member),(n,member)
    hx=xm["runtime"]["code_sha256"];hy=ym["runtime"]["code_sha256"]
    assert {k for k in hx.keys()|hy.keys() if hx.get(k)!=hy.get(k)}==allowed
    for k in allowed:
     if (baseline/k).exists():assert hx[k]==digest((baseline/k).read_bytes())
     else:assert k not in hx
     assert hy[k]==digest((ROOT/k).read_bytes())
     hx.pop(k,None);hy.pop(k,None)
    assert xm==ym,n
   del am["artifacts"][n],bm["artifacts"][n]
  assert am==bm
 return sorted(allowed)

def main():
 a=argparse.ArgumentParser()
 for k in ["out","baseline","polygon","point","chrome"]:a.add_argument(k,type=Path)
 a.add_argument("--allow-project-provenance-change",action="store_true")
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 fine=out/"synthetic-fine.csv";fine.write_bytes(D)
 coarse=out/"synthetic-coarse.csv";coarse.write_bytes(b"id;x;y;count\nc1;4321100;3210100;8\nc2;4321300;3210100;10\n")
 w1=out/"synthetic-A.tif";w1.write_bytes(base64.b64decode(raster([[1,1,1,1],[1,3,2,1]])))
 w2=out/"synthetic-B.tif";w2.write_bytes(base64.b64decode(raster([[2,1,1,1],[3,1,4,1]])))
 errors=[];external=[];records={}
 def start(browser,url,lang="en"):
  ctx=browser.new_context(viewport={"width":1280,"height":720},accept_downloads=True)
  def route(r):
   if r.request.url.startswith(url+"/"):r.continue_()
   else:external.append(r.request.url);r.abort()
  ctx.route("**/*",route);pg=ctx.new_page();pg.on("pageerror",lambda e:errors.append(str(e)))
  pg.goto(url+"/home");pg.locator("#lang").select_option(lang);pg.set_default_timeout(12000)
  return ctx,pg
 def grab(pg,phase,task,anchor=None,map_selector=None):
  if anchor:pg.locator(anchor).evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})")
  else:pg.evaluate("window.scrollTo(0,0)")
  pg.wait_for_timeout(150)
  pg.screenshot(path=out/f"{phase}-{task}.png")
  metrics=pg.evaluate(r"""selector=>{
    const txt=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    while(w.nextNode()){
      const t=w.currentNode,p=t.parentElement,s=t.textContent.trim().replace(/\s+/g,' ');
      if(!s||p.closest('script,style,svg title,[hidden]')||!p.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))continue;
      const closed=p.closest('details:not([open])');if(closed&&!closed.querySelector(':scope > summary')?.contains(p))continue;
      const r=document.createRange();r.selectNodeContents(t);
      const screen=[...r.getClientRects()].some(b=>{let l=Math.max(b.left,0),rr=Math.min(b.right,innerWidth),v=Math.max(b.top,0),bb=Math.min(b.bottom,innerHeight);if(rr<=l||bb<=v)return false;const hit=document.elementFromPoint((l+rr)/2,(v+bb)/2);return hit===p||p.contains(hit)});
      if(screen)txt.push(s);
    }
    const e=selector&&document.querySelector(selector);const b=e?.getBoundingClientRect();
    const area=b?Math.max(0,Math.min(innerWidth,b.right)-Math.max(0,b.left))*Math.max(0,Math.min(innerHeight,b.bottom)-Math.max(0,b.top)):0;
    return {visible_chars:txt.join(' ').length,viewport:[innerWidth,innerHeight],visible_map_px:Math.round(area),overflow:document.documentElement.scrollWidth>innerWidth+1};
   }""",map_selector)
  assert not metrics["overflow"],(task,metrics)
  records[phase][task]=metrics
 def mobile(pg,phase,task,anchor,map_selector=None):
  pg.set_viewport_size({"width":390,"height":844});language=pg.locator("#language" if pg.locator("#language").count() else "#lang")
  language.select_option("zh-CN");grab(pg,phase,task+"-mobile-zh",anchor,map_selector)
  pg.set_viewport_size({"width":1280,"height":720});language.select_option("en")
 def download(pg,selector,name):
  with pg.expect_download() as h:pg.locator(selector).click()
  dest=out/name;h.value.save_as(dest);return dest.read_bytes()
 def settle(pg):pg.locator("body:not([inert])").wait_for()
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  signatures={}
  for phase,url in [("before",base),("after",new)]:
   records[phase]={};signatures[phase]={};print(phase,"polygon",flush=True)
   # Real polygon QA, same input and action sequence.
   ctx,pg=start(b,url);l=pg.locator;actions=0
   l('[data-open="polygon"]').click();l('a.open[href="/generic"]').click();actions+=2;pg.wait_for_url(url+"/generic");pg.wait_for_load_state("networkidle");expect(l("#message")).to_contain_text("Choose two local polygon sources");settle(pg)
   for i,n in enumerate(["nyc-primary.geojson","osm-buildings.geojson"]):
    l("#uploads input[type=file]").nth(i).set_input_files(p.polygon/n);settle(pg);l("#uploads").get_by_role("button",name="Open layer").click();settle(pg);actions+=2
   l("#checkSpatial").click();settle(pg);actions+=1
   l("#guideSpatial").click();settle(pg);actions+=1
   assert pg.evaluate("view.project.snapshot.result.summary.spatial_summary.cases.total")==57
   signatures[phase]["polygon_snapshot"]=pg.evaluate("view.project.snapshot.sha256")
   grab(pg,phase,"polygon",None,"#canvas")
   records[phase]["polygon"]["actions"]=actions
   mobile(pg,phase,"polygon","#reviewOverview","#canvas")
   l("#thresholdOpen").click();l("#thresholdRun").click();settle(pg);actions+=2
   assert l("#thresholdResults .threshold-compare-card b").all_inner_texts()==["40","40","19"]
   signatures[phase]["sensitivity"]=digest(download(pg,'#thresholdResults button:has-text("Evidence JSON")',phase+"-sensitivity.json"))
   grab(pg,phase,"threshold",None,"#canvas")
   records[phase]["threshold"]["actions"]=actions
   mobile(pg,phase,"threshold","#thresholdResults","#canvas")
   if phase=="after":
    assert l(".workspace-menu").is_visible()
    l(".workspace-menu summary").click();assert l(".workspace-menu .workspace-links").is_visible();pg.keyboard.press("Escape");assert l(".workspace-menu .workspace-links").is_hidden()
   ctx.close()
   print(phase,"point",flush=True)
   # Real point audit from same public inputs; use clickable KPI instead of selector only after screenshots.
   ctx,pg=start(b,url);l=pg.locator;actions=0
   l('[data-task="guided-point"]').click();actions+=1
   l("#guidedFiles").set_input_files([p.point/"osm-tagged-points.geojson",p.point/"nyc-primary.geojson"]);l("#guidedCards").wait_for();actions+=1
   l("#semantics").select_option("representative");l("#analyze").click();l("#results").wait_for();actions+=2
   assert "102" in l("#reviewHeadline").inner_text()
   signatures[phase]["point_evidence"]=digest(download(pg,"#jsonExport",phase+"-point.json"))
   pg.locator("#results").evaluate("(e)=>e.scrollTop=0")
   grab(pg,phase,"point",None,"#map")
   records[phase]["point"]["actions"]=actions
   mobile(pg,phase,"point","#results","#map")
   if phase=="after":
    assert l(".layout>aside").is_hidden() and l("#workspaceSetupToggle").is_visible()
    for width,height,language in [(1280,720,"en"),(390,844,"zh-CN")]:
     pg.set_viewport_size({"width":width,"height":height});l("#lang").select_option(language)
     first=l("#faces button").first
     l(".face-table-scroll").evaluate("(e)=>{e.scrollTop=0;e.scrollLeft=0;e.scrollIntoView({block:'center'})}")
     assert first.get_attribute("title") and first.get_attribute("aria-label")
     assert pg.evaluate("""()=>{const t=document.querySelector('.face-table'),b=t.querySelector('tbody button'),h=t.querySelector('thead th');return t.getBoundingClientRect().width>=440 && getComputedStyle(b).whiteSpace==='nowrap' && getComputedStyle(h).position==='sticky' && getComputedStyle(h).whiteSpace==='nowrap' && [...t.querySelectorAll('tbody tr:first-child td:not(:first-child)')].every(e=>e.getAttribute('aria-label')?.includes(':')) && document.documentElement.scrollWidth<=innerWidth+1}""")
     pg.screenshot(path=out/f"after-point-table-{width}.png")
     full=first.get_attribute("title");first.click();assert full in l("#faceDetail").inner_text()
    pg.set_viewport_size({"width":1280,"height":720});l("#lang").select_option("en")
    l('[data-point-kpi="review"]').click();assert l("#filter").input_value()=="review"
    l('[data-point-kpi="review"]').click();assert l("#filter").input_value()=="all"
    l("#workspaceSetupToggle").click();assert l(".layout>aside").is_visible() and l("#semantics").is_visible()
   ctx.close()
   print(phase,"grid",flush=True)
   # Representative P3 route through real UI, exact published/missing support and two synthetic rasters.
   ctx,pg=start(b,url);l=pg.locator;actions=0
   l('[data-task="guided-cross-scale"]').click();actions+=1
   l("#source").set_input_files(fine);l("#csvSetup").wait_for();actions+=1
   def fills(values):
    nonlocal actions
    for k,v in values.items():l("#"+k).fill(v);actions+=1
   def select(k,v):
    nonlocal actions
    l("#"+k).select_option(v);actions+=1
   def check(k):
    nonlocal actions
    l("#"+k).check();actions+=1
   def click(k):
    nonlocal actions
    l("#"+k).click();actions+=1
   fills({"crs":"EPSG:3035","size":"100","originX":"0","originY":"0","metadata":"Synthetic published support test","csvID":"id","csvX":"x","csvY":"y","csvValue":"count","csvMissing":'["NA"]',"csvZero":'["-"]',"csvScope":"[43210,32100,43214,32102]"})
   select("position","center");check("confirm");check("csvConfirmed");click("run");l("#crossScalePanel").wait_for()
   if not l("#csCoarseInput").evaluate("(e)=>e.open"):click("csCoarseInput summary")
   l("#csCoarseFile").set_input_files(coarse);actions+=1
   fills({"csSize":"200","csOX":"0","csOY":"0","csCoarseReference":"Synthetic aligned 200 m grid","csIndicator":"Test count","csUnit":"items","csDate":"2020","csReference":"Synthetic same-source publication","csID":"id","csX":"x","csY":"y","csValue":"count","csMissing":'["NA"]',"csZero":'["-"]'})
   select("csPosition","center")
   if not l("#csConnectedInput").evaluate("(e)=>e.open"):click("csConnectedInput summary")
   if not l("#csConnectedMode").is_checked():check("csConnectedMode")
   def weight(file,label):
    nonlocal actions
    l("#csWeightFile").set_input_files(file);actions+=1
    expect(l("#csWeightBand option")).to_have_count(1,timeout=10000)
    fills({"csWeightUnit":"relative density","csWeightReference":label})
    check("csWeightConfirm");check("csConfirm");click("csRun");expect(l("#csBundle")).to_be_enabled(timeout=60000)
   weight(w1,"Synthetic A");click("rcPin");weight(w2,"Synthetic B");check("rcSensitivity");click("rcCompare");expect(l("#rcBundle")).to_be_enabled(timeout=60000)
   package=download(pg,"#rcBundle",phase+"-grid.zip")
   signatures[phase]["grid_zip"]=digest(package)
   with zipfile.ZipFile(out/(phase+"-grid.zip")) as z:
    chain=json.loads(z.read("chain.json"));assert chain["support"]["totals"]["expected"]==8 and chain["scenario"]["sample"]["reference_scored_n"]==3
    signatures[phase]["grid_chain"]=chain["sha256"]
   grab(pg,phase,"grid","#researchChain","#rcMaps")
   records[phase]["grid"]["actions"]=actions
   mobile(pg,phase,"grid","#researchChain","#rcMaps")
   if phase=="after":
    l("#rcCounts details summary").first.click();assert l("#rcCounts details").first.evaluate("(e)=>e.open")
    l("#rcCounts details summary").first.click();assert not l("#rcCounts details").first.evaluate("(e)=>e.open")
    assert l("#rcEvidence").is_visible() and not l("#rcEvidence").evaluate("(e)=>e.open")
   ctx.close()
  b.close()
 provenance_changes=[]
 if p.allow_project_provenance_change:
  assert {k:v for k,v in signatures["before"].items() if k!="grid_zip"}=={k:v for k,v in signatures["after"].items() if k!="grid_zip"},signatures
  provenance_changes=verified_provenance_only(out/"before-grid.zip",out/"after-grid.zip",p.baseline.resolve())
 else:assert signatures["before"]==signatures["after"],signatures
 assert not errors and not external,(errors,external)
 result=dict(metrics=records,signatures=signatures["after"],verified_provenance_changes=provenance_changes,errors=errors,external=external)
 (out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
 print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
