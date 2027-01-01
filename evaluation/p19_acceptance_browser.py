"""P19 actual-browser source health, result layout and validated receipt handoff."""
import argparse, io, json, zipfile, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve
ROOT=Path(__file__).resolve().parents[1]

def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("out",type=Path)
 ap.add_argument("--baseline",action="store_true")
 ap.add_argument("--chromium",type=Path,required=True)
 a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 errors=[];external=[];report=[]
 originals=[ROOT/"demo/fictional-primary.geojson",ROOT/"demo/fictional-reference.geojson"]
 empty=out/"broken.geojson";empty.write_text("invalid json")
 unknown=out/"unknown.geojson";unknown.write_text(json.dumps({**json.loads(originals[0].read_text()),"crs":None}))
 bad=out/"line.geojson";bad.write_text(json.dumps({"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"LineString","coordinates":[[0,0],[1,1]]}}]}))
 with serve(ROOT,out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(a.chromium.resolve()),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  for lang in ["en","zh-CN"]:
   c=b.new_context(viewport={"width":1366,"height":768},accept_downloads=True)
   c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
   c.on("dialog",lambda d:d.accept())
   pg=c.new_page();pg.goto(url+"/");pg.locator("#lang").select_option(lang)
   pg.locator('a[href="/health"]').click();pg.locator("#sourceFiles").set_input_files([empty,unknown,bad])
   expect(pg.locator("#healthFailures .rejected")).to_have_count(3,timeout=60000)
   pg.locator("#sourceFiles").set_input_files(originals)
   expect(pg.locator("#inventory .source-card")).to_have_count(2,timeout=60000)
   overview=pg.locator("#healthOverview").inner_text();block=pg.locator("#healthOverview .health-numbers .block strong").inner_text()
   health={"overview":overview,"blocking":block,"rejected":pg.locator("#healthFailures .rejected").count(),"rejected_visible":pg.locator("#healthFailures .rejected").first.is_visible()}
   pg.screenshot(path=out/f"{lang}-health.png")
   with c.expect_page() as h:pg.locator("#launchPolygon").click()
   child=h.value;expect(child.locator("#projectLinkStatus")).to_contain_text("Sources ready" if lang=="en" else "源已就绪",timeout=60000)
   assert child.locator("#recordProjectRun").is_disabled() or a.baseline
   child.locator("#checkSpatial").click();expect(child.locator("#reviewOverview")).to_be_visible(timeout=60000)
   child.wait_for_timeout(500)
   metrics=child.locator("#canvas").evaluate("(e)=>{let r=e.getBoundingClientRect(),p=e.closest('article').getBoundingClientRect();return {height:r.height,top:r.top,bottom:r.bottom,visible:Math.max(0,Math.min(innerHeight,p.bottom,r.bottom)-Math.max(0,p.top,r.top))}}")
   status=child.locator("#projectLinkStatus").inner_text()
   child.screenshot(path=out/f"{lang}-map.png")
   report.append({"lang":lang,"health":health,"map":metrics,"status":status,"snapshot":child.evaluate("view.project.snapshot.sha256")})
   if not a.baseline:
    assert block=="0" and not health["rejected_visible"]
    pg.locator("#healthHistoryTitle").click()
    expect(pg.locator("#healthFailures .rejected").first).to_be_visible()
    pg.locator("#healthHistoryTitle").click()
    pg.set_viewport_size({"width":390,"height":844})
    assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    pg.set_viewport_size({"width":1366,"height":768})
    assert "degree / degree" not in pg.locator("#inventory").inner_text() if lang=="zh-CN" else True
    expect(child.locator("#projectLinkStatus")).to_contain_text("Analysis complete" if lang=="en" else "分析完成")
    assert metrics["height"]>=400 and metrics["visible"]>=390,metrics
    expect(child.locator("#recordProjectRun")).to_be_enabled()
    child.locator("#side textarea").fill("P19 controlled review note")
    child.locator("#side select").select_option("Review completed")
    child.locator("#recordProjectRun").click()
    expect(pg.locator("#runs .run-row")).to_have_count(1)
    child.locator("#deliver").click()
    with child.expect_download() as h:child.locator("#exportBundle").click()
    raw=Path(h.value.path()).read_bytes()
    receipt=c.new_page();receipt.goto(url+"/");receipt.locator('a[href="/evidence-check"]').click()
    receipt.locator("#file").set_input_files({"name":"evidence.zip","mimeType":"application/zip","buffer":raw});receipt.locator("#check").click()
    expect(receipt.locator("#results")).to_be_visible(timeout=60000)
    with receipt.expect_download() as h:receipt.locator("#downloadVerifiedProject").click()
    actual=Path(h.value.path()).read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
     assert actual==z.read("project.json")
     members={k:z.read(k) for k in z.namelist()}
    assert json.loads(actual)["snapshot"]["sha256"]==receipt.evaluate("outcome.identity_sha256")
    members["project.json"]+=b" ";buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
     for k,v in members.items():z.writestr(k,v)
    receipt.locator("#file").set_input_files({"name":"tampered.zip","mimeType":"application/zip","buffer":buf.getvalue()})
    expect(receipt.locator("#downloadVerifiedProject")).to_be_hidden()
    receipt.locator("#check").click();expect(receipt.locator("#status")).to_contain_text("hash mismatch" if lang=="en" else "哈希不匹配")
    expect(receipt.locator("#downloadVerifiedProject")).to_be_hidden()
    # Check exact bytes once more, explicitly follow original workflow, and
    # demonstrate prior decision restoration only after matching originals.
    receipt.locator("#file").set_input_files({"name":"evidence.zip","mimeType":"application/zip","buffer":raw});receipt.locator("#check").click()
    expect(receipt.locator("#results")).to_be_visible(timeout=60000)
    receipt.locator("#open").click();expect(receipt.locator("#uploads input[type=file]").first).to_be_attached()
    receipt.locator("#project").set_input_files({"name":"project.json","mimeType":"application/json","buffer":actual})
    expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
    assert receipt.evaluate("Boolean(stale)")
    receipt.locator("#import").click()
    for i,source in enumerate(originals):
     receipt.locator("#uploads input[type=file]").nth(i).set_input_files(source)
     expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
     receipt.locator("#uploads .card").nth(i).get_by_role("button",name="Open layer" if lang=="en" else "打开图层").click()
     expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
    receipt.locator("#rebind").click();expect(receipt.locator("body:not([inert])")).to_be_visible(timeout=60000)
    assert not receipt.evaluate("stale")
    assert receipt.evaluate("view.project.snapshot.sha256")==json.loads(actual)["snapshot"]["sha256"]
    assert receipt.evaluate("view.project.reviews")==json.loads(actual)["reviews"]
    assert any(v["note"]=="P19 controlled review note" for v in json.loads(actual)["reviews"].values())
    report[-1]["rebind_same_snapshot_and_review"]=True
    report[-1]["verified_download_exact_bytes"]=True
    if lang=="en":
     # Controlled version: one small geometry shift; ID remains explicit.
     from shapely.geometry import shape,mapping
     from shapely.affinity import translate
     changed=json.loads(originals[0].read_text())
     changed["features"][0]["geometry"]=mapping(translate(shape(changed["features"][0]["geometry"]),xoff=.000004))
     new_source=out/"controlled-shift.geojson";new_source.write_text(json.dumps(changed))
     owner=c.new_page();owner.goto(url+"/health");owner.locator("#sourceFiles").set_input_files([new_source,originals[1]])
     expect(owner.locator("#launchPolygon")).to_be_enabled(timeout=60000)
     with c.expect_page() as h:owner.locator("#launchPolygon").click()
     newer=h.value;expect(newer.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
     newer.locator("#checkSpatial").click();expect(newer.locator("#reviewOverview")).to_be_visible(timeout=60000)
     newer.locator("#versionDetails summary").click()
     newer.locator("#versionProject").set_input_files({"name":"project.json","mimeType":"application/json","buffer":actual})
     newer.locator("#versionPrimary").set_input_files(originals[0]);newer.locator("#versionComparison").set_input_files(originals[1])
     newer.locator("#versionPrimaryId").fill("label");newer.locator("#versionComparisonId").fill("label");newer.locator("#versionDeclare").check()
     newer.locator("#versionRun").click();expect(newer.locator("#versionResults")).to_be_visible(timeout=60000)
     version=newer.evaluate("versionReport")
     assert version["current_counts"]["changed"]>=1
     assert not newer.evaluate("Object.keys(view.project.reviews).length")
     assert any(n["note"]=="P19 controlled review note" for r in version["rows"] for n in r["previous_reviews"])
     report[-1]["controlled_version_counts"]=version["current_counts"]
    # Source/config edits invalidate recording even after a completed result.
    child.locator("#compare").click()
    child.locator("#focusMap").click()
    child.locator("#objective").fill("P19 changed objective")
    expect(child.locator("#projectLinkStatus")).to_contain_text("historical" if lang=="en" else "历史结果")
    expect(child.locator("#recordProjectRun")).to_be_disabled()
   c.close()
  b.close()
 assert not errors,errors
 assert not external,external
 print(json.dumps({"report":report,"external_requests":len(external),"page_errors":len(errors)},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
