"""P8 actual NYC offline map workflow: compare P7 and P8, same original sources."""
import argparse, json, hashlib, math
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","polygon","point","chrome"):a.add_argument(k,type=Path)
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 primary=p.polygon/"nyc-primary.geojson";comp=p.polygon/"osm-buildings.geojson";points=p.point/"osm-tagged-points.geojson"
 errors=[];external=[];report={};sig={}
 def start(browser,url):
  c=browser.new_context(viewport={"width":1280,"height":800},accept_downloads=True)
  c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
  pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.set_default_timeout(12000)
  pg.goto(url+"/home");pg.locator("#lang").select_option("en");return c,pg
 def download(pg,selector,name):
  with pg.expect_download() as h:pg.locator(selector).click()
  dest=out/name;h.value.save_as(dest);return dest.read_bytes()
 def settle(pg):pg.locator("body:not([inert])").wait_for()
 def screen(pg,name,top=True):
  if top:pg.evaluate("window.scrollTo(0,0)")
  pg.wait_for_timeout(200);pg.screenshot(path=out/(name+".png"))
 def polygon(pg,url):
  l=pg.locator;l('[data-open="polygon"]').click();l('a.open[href="/generic"]').click()
  expect(l("#message")).to_contain_text("Choose two local polygon sources");settle(pg)
  for i,f in enumerate((primary,comp)):
   l("#uploads input[type=file]").nth(i).set_input_files(f);settle(pg);l("#uploads").get_by_role("button",name="Open layer").click();settle(pg)
  l("#checkSpatial").click();settle(pg);expect(l("#canvas")).to_be_visible()
  pg.wait_for_function("()=>map?.camera!=null")
  return pg.evaluate("view.project.snapshot.sha256")
 def select_map_case(pg,relation):
  # Sample actual projected footprint interior, prefer unambiguous case IDs.
  pos=pg.evaluate("""rel=>{const all=view.project.snapshot.result.cases,possible=new Set(all.filter(c=>c.relation===rel&&c.id!==selected).map(c=>c.id)),r=map.canvas.getBoundingClientRect();
   for(const c of all.filter(c=>possible.has(c.id)))for(const source of slots)for(const id of c.members[source]){
    const shape=map.shapes[source].get(id);if(!shape)continue;const b=shape.bounds;
    for(let i=1;i<10;i++)for(let j=1;j<10;j++){const [x,y]=map.pixelAt(b[0]+(b[2]-b[0])*i/10,b[1]+(b[3]-b[1])*j/10);
     if(x<4||y<4||x>r.width-4||y>r.height-4)continue;const hs=map.findHits(x,y).map(h=>view.map.features[h.source][h.id].case);
     if(hs.length&&hs.every(h=>h===c.id))return {x,y,id:c.id};}
   }return null}""",relation)
  assert pos,relation;pg.locator("#canvas").click(position={"x":pos["x"],"y":pos["y"]});assert pg.evaluate("selected")==pos["id"];return pos["id"]
 def point(pg,url):
  l=pg.locator;l('[data-task="guided-point"]').click()
  l("#guidedFiles").set_input_files([points,primary]);l("#guidedCards").wait_for()
  l("#semantics").select_option("representative");l("#guidedAdvanced summary").click();l("#radius").fill("25")
  l("#analyze").click();l("#results").wait_for(); expect(l("#jsonExport")).to_be_enabled()
  return pg.evaluate("result.sha256")
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
  for phase,url in [("before",base),("after",new)]:
   print(phase,"polygon",flush=True);sig[phase]={}
   c,pg=start(b,url);l=pg.locator;sig[phase]["polygon"]=polygon(pg,url)
   l("#referencePanel summary").click();l("#referenceFile").set_input_files(p.point/"osm-context.geojson");expect(l("#referenceVisible")).to_be_checked();pg.wait_for_function("()=>Number(document.querySelector('#canvas').dataset.referenceFeatures)>0")
   reference_count=pg.evaluate("Number(document.querySelector('#canvas').dataset.referenceFeatures)")
   l("#referencePanel summary").click();screen(pg,phase+"-polygon-all")
   if phase=="before":
    l("#filterRelation").select_option("one_to_many");expect(l("#list button")).to_have_count(1)
    l("#list button").first.click();l("#locate").click();pg.wait_for_timeout(150)
    report["baseline_complex_actions"]=3
   else:
    counts=pg.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('[data-map-relation]')].map(e=>[e.dataset.mapRelation,Number(e.dataset.total)]))""")
    assert sum(counts.values())==57 and counts["no_candidate"]==18 and counts["complex"]==1,counts
    assert counts["one_to_one_cue"]+counts["one_to_one_no_cue"]==38
    assert counts["complex"]+counts["no_candidate"]+counts["one_to_one_cue"]==50
    assert pg.evaluate("reviewOverlay().length")==57
    camera=pg.evaluate("({...map.camera})")
    l('[data-map-relation="complex"]').click();assert pg.evaluate("map.camera")==camera
    expect(l("#list button")).to_have_count(1);assert pg.evaluate("selected===filteredCases()[0].id")
    l("#fitFiltered").click();pg.wait_for_timeout(150);report["project_complex_actions"]=2;report["map_case_categories"]=counts
   focus=pg.evaluate("({...map.camera})")
   assert pg.evaluate("view.project.snapshot.result.cases.find(c=>c.id===selected).relation")=="one_to_many"
   report[phase+"_complex_camera"]=focus;screen(pg,phase+"-polygon-complex")
   if phase=="after":
    # From a map legend filter to selected record and back to the filtered queue.
    l('[data-map-relation="no_candidate"]').click();expect(l("#list button")).to_have_count(18)
    l("#fitFiltered").click();pg.wait_for_timeout(150)
    before=pg.evaluate("({...map.camera})");target=select_map_case(pg,"no_candidate")
    assert pg.evaluate("map.camera")==before;expect(l("#list button[aria-current=true]")).to_have_count(1)
    assert l("#list button[aria-current=true]").get_attribute("data-id")==target
    l("#side select").select_option("Review completed")
    l("#filterReview").select_option("reviewed");expect(l("#list button")).to_have_count(1)
    assert l('[data-map-relation="no_candidate"]').get_attribute("data-filtered")=="1"
    l('[data-map-relation="complex"]').click();expect(l("#list button")).to_have_count(0)
    assert l("#filterReview").input_value()=="reviewed";expect(l("#fitFiltered")).to_be_disabled()
    l("#filterReview").select_option("all");l('[data-map-relation="complex"]').click()
    expect(l("#list button")).to_have_count(57)
    l("#fit").click();pg.wait_for_timeout(100)
    scale=pg.evaluate("map.camera.scale");x=pg.evaluate("map.camera.x");l("#canvas").focus();pg.keyboard.press("ArrowRight");assert pg.evaluate("map.camera.x")>x;assert pg.evaluate("map.camera.scale")==scale
    pg.keyboard.press("Home");l("#referencePanel summary").click();l("#referenceVisible").uncheck();pg.wait_for_timeout(100);assert not pg.evaluate("document.querySelector('#canvas').dataset.referenceFeatures")
    l("#referenceVisible").check();pg.wait_for_function("()=>Number(document.querySelector('#canvas').dataset.referenceFeatures)>0");l("#referencePanel summary").click()
    l("#language").select_option("zh-CN");pg.set_viewport_size({"width":390,"height":844});l("#mapReviewLegend").scroll_into_view_if_needed();screen(pg,"after-polygon-mobile-zh",False);assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    pg.set_viewport_size({"width":1280,"height":800});l("#language").select_option("en")
    l("#thresholdOpen").click();l("#thresholdRun").click();settle(pg);expect(l("#mapReviewLegend")).to_be_hidden()
    assert l("#thresholdResults .threshold-compare-card b").all_inner_texts()==["40","40","19"]
    sig[phase]["threshold"]=sha(download(pg,'#thresholdResults button:has-text("Evidence JSON")',phase+"-threshold.json"))
   else:
    l("#thresholdOpen").click();l("#thresholdRun").click();settle(pg)
    sig[phase]["threshold"]=sha(download(pg,'#thresholdResults button:has-text("Evidence JSON")',phase+"-threshold.json"))
   report["polygon_reference_features"]=reference_count;c.close()
   print(phase,"point",flush=True);c,pg=start(b,url);l=pg.locator;sig[phase]["point"]=point(pg,url)
   sig[phase]["point_evidence"]=sha(download(pg,"#jsonExport",phase+"-point.json"))
   if phase=="after":l("#pointReferencePanel summary").click()
   l("#context").set_input_files(p.point/"osm-context.geojson");expect(l("#contextName")).to_contain_text("osm-context.geojson")
   if phase=="after":l("#pointReferencePanel summary").click()
   pg.wait_for_function("()=>context!==null");pg.locator("#results").evaluate("(e)=>e.scrollTop=0");screen(pg,phase+"-point-all")
   if phase=="before":l("#filter").select_option("review");l("#fit").click()
   else:
    labels=pg.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('[data-map-point-status]')].map(e=>[e.dataset.mapPointStatus,[Number(e.dataset.total),Number(e.dataset.mapped)]]))""")
    assert labels=={"good":[47,47],"review":[14,14],"unmatched":[41,41],"invalid":[0,0]},labels
    l('[data-map-point-status="review"]').click();assert l("#filter").input_value()=="review"
    expect(l("#caseList button")).to_have_count(14);expect(l("#map")).to_have_attribute("data-filtered-points","14")
    l("#fitPointFilter").click()
    report["point_map_categories"]=labels
   scale=pg.evaluate("viewport.scale");report[phase+"_point_review_scale"]=scale
   assert pg.evaluate("markerPositions.filter(c=>c.visible).length")==14
   pg.locator("#results").evaluate("(e)=>e.scrollTop=0");screen(pg,phase+"-point-review")
   # Select a point that is certainly outside a deliberately zoomed view.
   pg.evaluate("viewport.focusGeometry(result.cases.find(c=>currentFilter(c)&&c.point).point)")
   target=pg.evaluate("""()=>markerPositions.find(m=>m.visible&&(m.x<0||m.y<0||m.x>canvas.width||m.y>canvas.height))?.key""")
   assert target
   prior_scale=pg.evaluate("viewport.scale")
   l('[data-point-key="'+target+'"]').click()
   assert pg.evaluate("selected")==target
   visible=pg.evaluate("""key=>{const m=markerPositions.find(m=>m.key===key);return m.x>=0&&m.x<=canvas.width&&m.y>=0&&m.y<=canvas.height}""",target)
   report[phase+"_list_target_visible_after_one_click"]=visible
   assert pg.evaluate("viewport.scale")==prior_scale
   if phase=="after":
    assert visible
    l("#zoomSelectedPoint").click();assert pg.evaluate("viewport.zoomRatio()")>1
    l("#fitPointFilter").click()
    # Actual map click picks an isolated in-filter marker; no forced recenter.
    pos=pg.evaluate("""()=>{const r=canvas.getBoundingClientRect(),m=markerPositions.find(m=>m.visible&&m.key!==selected&&m.x>10&&m.y>10&&m.x<canvas.width-10&&m.y<canvas.height-10&&markerPositions.filter(n=>n.visible&&n.key!==m.key).every(n=>Math.hypot(n.x-m.x,n.y-m.y)>10));return m&&{key:m.key,x:m.x*r.width/canvas.width,y:m.y*r.height/canvas.height}}""")
    assert pos;cam=pg.evaluate("[viewport.center,viewport.scale]");l("#map").click(position={"x":pos["x"],"y":pos["y"]});assert pg.evaluate("selected")==pos["key"];assert pg.evaluate("[viewport.center,viewport.scale]")==cam;expect(l("#caseList button[aria-pressed=true]")).to_have_attribute("data-point-key",pos["key"])
    l("#pointReferencePanel summary").click();l("#pointContextVisible").uncheck();assert pg.evaluate("context.features.length")>0;l("#pointContextVisible").check();l("#pointReferencePanel summary").click()
    l("#filter").select_option("unmatched");expect(l('[data-map-point-status="unmatched"]')).to_have_attribute("aria-pressed","true")
    l("#lang").select_option("zh-CN");pg.set_viewport_size({"width":390,"height":844});l("#pointMapLegend").scroll_into_view_if_needed();screen(pg,"after-point-mobile-zh",False);assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    pg.set_viewport_size({"width":1280,"height":800});l("#lang").select_option("en");l("#workspaceSetupToggle").click();l("#guidedAdvanced summary").click() if not l("#guidedAdvanced").evaluate("(e)=>e.open") else None;l("#radius").fill("26");expect(l("#pointMapLegend")).to_be_hidden();expect(l("#fitPointFilter")).to_be_hidden();expect(l("#jsonExport")).to_be_disabled()
   c.close()
  b.close()
 assert sig["before"]==sig["after"],sig
 assert report["before_list_target_visible_after_one_click"] is False and report["after_list_target_visible_after_one_click"] is True
 assert not errors and not external,(errors,external)
 report.update(signatures=sig["after"],errors=errors,external=external)
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
