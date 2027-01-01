"""P20 offline, existing-sample acceptance. Never acquires source files.
Usage: python -B evaluation/p20_real_mobile_browser.py OUT NYC_PAIR NY_POINTS CHROME
"""
import argparse,hashlib,io,json,zipfile,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve
from version_review_browser import graph
from evidence_reception_browser import members
ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 ap=argparse.ArgumentParser()
 for k in ("out","pair","point","chrome"):ap.add_argument(k,type=Path)
 a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 files=[a.pair.resolve()/x for x in ("nyc-primary.geojson","osm-buildings.geojson")]
 pointfiles=[a.point.resolve()/x for x in ("osm-tagged-points.geojson","nyc-primary.geojson")]
 hashes=[sha(f.read_bytes()) for f in files+pointfiles]
 assert hashes==["b58729a73bda712b3263cdc0668dcf742b9b4508434d313401c02d8bc95bd64a","a973cef285c9b993a7d15aa038ea5280cf5c23b49d4d5decb08231db1f86151d","7d8aa8aa9e83d71262b0cc32fe119363470140bca740a34bf1b4ea31f78a0335","cbf786379f42efd2143c4cbb0d11bcb4c270a6808ff68b3ef3517b4ddb11e7c6"],hashes
 for k in ("TMP","TEMP","TMPDIR"):os.environ[k]=str(out)
 broken=out/"broken.geojson";broken.write_text("invalid json")
 external=[];errors=[];report=[]
 with serve(ROOT,out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(a.chrome.resolve()),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  for lang,size in (("en",(1366,768)),("en",(390,844)),("zh-CN",(390,844))):
   mobile=size[0]<600;label=f"{lang}-{size[0]}"
   c=b.new_context(viewport={"width":size[0],"height":size[1]},accept_downloads=True,has_touch=mobile,is_mobile=mobile,device_scale_factor=1)
   c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
   c.on("dialog",lambda d:d.accept())
   def check_layout(pg,label_):
    result=pg.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,clientWidth:document.documentElement.clientWidth})")
    assert result["scrollWidth"]<=result["width"]+1,(label_,result)
    assert result["width"]==size[0],(label_,result)
    pg.screenshot(path=out/f"{label}-{label_}.png")
    return result
   pg=c.new_page();pg.goto(url+"/");pg.locator("#lang").select_option(lang);check_layout(pg,"home")
   pg.locator('a[href="/health"]').click();pg.locator("#sourceFiles").set_input_files(broken);expect(pg.locator("#healthFailures .rejected")).to_have_count(1)
   pg.locator("#sourceFiles").set_input_files(files);expect(pg.locator("#inventory .source-card")).to_have_count(2,timeout=60000)
   assert pg.locator("#healthOverview .health-numbers .block strong").inner_text()=="0"
   assert not pg.locator("#healthFailures .rejected").first.is_visible()
   pg.locator("#healthHistoryTitle").click();expect(pg.locator("#healthFailures .rejected")).to_be_visible();pg.locator("#healthHistoryTitle").click()
   check_layout(pg,"health")
   with c.expect_page() as h:pg.locator("#launchPolygon").click()
   p=h.value;expect(p.locator("#recordProjectRun")).to_be_disabled();expect(p.locator("#checkSpatial")).to_be_enabled(timeout=60000)
   p.locator("#checkSpatial").click();expect(p.locator("#reviewOverview")).to_be_visible(timeout=60000);expect(p.locator("#recordProjectRun")).to_be_enabled()
   result=p.evaluate("view.project.snapshot.result");snap=p.evaluate("view.project.snapshot.sha256")
   groups,_,incident=graph(files,result)
   edges={e for group in groups.values() for e in incident(group)}
   assert len(groups)==57 and len(edges)==66 and sum(e[2] for e in edges)==40,(len(groups),len(edges))
   category=p.evaluate("Object.fromEntries([...document.querySelectorAll('[data-map-relation]')].map(e=>[e.dataset.mapRelation,Number(e.dataset.total)]))")
   assert category=={"no_candidate":18,"complex":1,"one_to_one_cue":31,"one_to_one_no_cue":7},category
   p.locator('[data-map-relation="no_candidate"]').click();expect(p.locator("#list button")).to_have_count(18);p.locator("#fitFiltered").click()
   p.locator("#canvas").scroll_into_view_if_needed();p.wait_for_timeout(200)
   map_size=p.locator("#canvas").evaluate("(el)=>{let r=el.getBoundingClientRect();return {width:r.width,height:r.height,visible:Math.max(0,Math.min(innerHeight,r.bottom)-Math.max(0,r.top))}}")
   assert map_size["width"]>=250 and map_size["height"]>=160,map_size
   if mobile:
    controls=p.evaluate("""()=>{const a=document.querySelector('article'),r=a.getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect(),t=document.querySelector('#tools').getBoundingClientRect(),buttons=[...document.querySelectorAll('#tools button:not([hidden])')].filter(e=>e.getClientRects().length).map(e=>e.getBoundingClientRect());return {articleScroll:a.scrollHeight-a.clientHeight,stageHeight:s.height,toolbarInside:buttons.every(b=>b.left>=s.left-1&&b.right<=s.right+1&&b.top>=s.top-1&&b.bottom<=s.bottom+1&&b.top>=r.top-1&&b.bottom<=r.bottom+1),toolbarHeight:t.height}}""")
    assert controls["articleScroll"]<=1 and controls["toolbarInside"] and controls["stageHeight"]>=280,controls
    p.locator("#plus").tap();p.locator("#minus").tap();p.locator("#fitFiltered").tap()
    p.locator("#canvas").scroll_into_view_if_needed();p.wait_for_timeout(200)
   # Direct actual map selection, sample unique hit inside a different filtered case.
   pos=p.evaluate("""()=>{const r=map.canvas.getBoundingClientRect();
    for(const c of view.project.snapshot.result.cases.filter(c=>c.relation==='no_candidate'&&c.id!==selected))
     for(const source of slots)for(const id of c.members[source]){
      const shape=map.shapes[source].get(id);if(!shape)continue;const b=shape.bounds;
      for(let i=1;i<10;i++)for(let j=1;j<10;j++){const [x,y]=map.pixelAt(b[0]+(b[2]-b[0])*i/10,b[1]+(b[3]-b[1])*j/10);
       if(x<4||y<4||x>r.width-4||y>r.height-4)continue;const hs=map.findHits(x,y).map(h=>view.map.features[h.source][h.id].case);
       if(hs.length&&hs.every(h=>h===c.id))return {x,y,id:c.id};}
     }return null}""")
   assert pos,label
   if mobile:p.locator("#canvas").tap(position={"x":pos["x"],"y":pos["y"]})
   else:p.locator("#canvas").click(position={"x":pos["x"],"y":pos["y"]})
   assert p.evaluate("selected")==pos["id"]
   expect(p.locator("#list button[aria-current=true]")).to_have_attribute("data-id",pos["id"])
   check_layout(p,"map-queue")
   p.locator("#list button").last.click();case=p.evaluate("selected")
   p.locator("#side textarea").fill("P20 verified test note")
   p.locator("#side select").select_option("Review completed")
   p.locator("#recordProjectRun").click();expect(pg.locator("#runs .run-row")).to_have_count(1)
   check_layout(p,"review")
   p.locator("#deliver").click()
   with p.expect_download() as h:p.locator("#exportBundle").click()
   raw=Path(h.value.path()).read_bytes();with_members=members(raw)
   with zipfile.ZipFile(io.BytesIO(raw)) as z:project=z.read("project.json")
   saved=json.loads(project);assert saved["snapshot"]["sha256"]==snap and saved["reviews"][case]["note"]=="P20 verified test note"
   check_layout(p,"deliver")
   receipt=c.new_page();receipt.goto(url+"/");receipt.locator('a[href="/evidence-check"]').click()
   receipt.locator("#file").set_input_files({"name":"review.zip","mimeType":"application/zip","buffer":raw});receipt.locator("#check").click()
   expect(receipt.locator("#downloadVerifiedProject")).to_be_visible(timeout=60000)
   assert receipt.evaluate("outcome.identity_sha256")==snap and receipt.evaluate("outcome.verified_members")==with_members
   assert not receipt.evaluate("outcome.originals_replayed")
   with receipt.expect_download() as h:receipt.locator("#downloadVerifiedProject").click()
   assert Path(h.value.path()).read_bytes()==project
   check_layout(receipt,"receipt")
   receipt.locator("#open").click();receipt.locator("#project").set_input_files({"name":"project.json","mimeType":"application/json","buffer":project})
   expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000);assert receipt.evaluate("Boolean(stale)")
   receipt.locator("#import").click()
   for i,source in enumerate(files):
    receipt.locator("#uploads input[type=file]").nth(i).set_input_files(source)
    expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
    receipt.locator("#uploads .card").nth(i).get_by_role("button",name="Open layer" if lang=="en" else "打开图层").click()
    expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
   receipt.locator("#rebind").click();expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
   assert not receipt.evaluate("stale") and receipt.evaluate("view.project.snapshot.sha256")==snap
   assert receipt.evaluate("view.project.reviews")==saved["reviews"]
   check_layout(receipt,"rebound")
   row={"lang":lang,"viewport":size,"polygon_sha256":snap,"groups":len(groups),"intersections":len(edges),"accepted":sum(e[2] for e in edges),"categories":category,"map":map_size,"verified_members":with_members,"exact_project_rebind":True}
   if mobile:
    row["map_controls"]=controls
    point=c.new_page();point.goto(url+"/");point.locator('[data-task="guided-point"]').click()
    point.locator("#guidedFiles").set_input_files(pointfiles);point.locator("#guidedCards").wait_for()
    point.locator("#semantics").select_option("representative")
    point.locator("#guidedAdvanced summary").click();point.locator("#radius").fill("25")
    point.locator("#analyze").click();expect(point.locator("#results")).to_be_visible(timeout=60000)
    labels=point.evaluate("Object.fromEntries([...document.querySelectorAll('[data-map-point-status]')].map(e=>[e.dataset.mapPointStatus,Number(e.dataset.total)]))")
    assert labels=={"good":47,"review":14,"unmatched":41,"invalid":0},labels
    point.locator('[data-map-point-status="review"]').click();expect(point.locator("#caseList button")).to_have_count(14);point.locator("#fitPointFilter").click()
    point.locator("#caseList button").last.click();point.locator("#detail textarea").fill("P20 point test")
    check_layout(point,"point-review")
    with point.expect_download() as h:point.locator("#jsonExport").click()
    ev=json.loads(Path(h.value.path()).read_bytes())
    row.update(point_counts=labels,point_sha256=point.evaluate("result.sha256"),point_export=bool(ev))
   report.append(row);print(json.dumps(row,ensure_ascii=True),flush=True);c.close()
  b.close()
 assert not errors and not external,(errors,external)
 assert len({r["polygon_sha256"] for r in report})==1
 assert len({r["point_sha256"] for r in report if "point_sha256" in r})==1
 assert hashes==[sha(f.read_bytes()) for f in files+pointfiles]
 (out/"report.json").write_text(json.dumps({"runs":report,"input_hashes":hashes,"external_requests":len(external),"page_errors":len(errors)},indent=2),encoding="utf-8")
if __name__=="__main__":main()
