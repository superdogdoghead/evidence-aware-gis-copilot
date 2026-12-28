"""Actual local GUI evidence transfer, public same-source holdout and verified reopen."""
import json,os,subprocess,sys,time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.transfer_reference import verify
def main():
    out=Path(sys.argv[1]).resolve();folder=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"TEMP":str(out),"TMP":str(out),"PROJ_NETWORK":"OFF","PYTHONUTF8":"1"}
    for k in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(k,None)
    log=(out/"transfer-server.log").open("w",encoding="utf8");port=8801;url=f"http://127.0.0.1:{port}"
    server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[];errors=[];downloads=[]
    try:
        for i in range(50):
            try:
                with urlopen(url+"/attribute-transfer",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            ctx=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            ctx.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            page=ctx.new_page();page.goto(url+"/generic")
            with ctx.expect_page() as p:page.locator('a[href="/attribute-transfer"]').click()
            page=p.value;page.wait_for_load_state();page.on("pageerror",lambda e:errors.append(str(e)));page.on("download",lambda d:downloads.append(d.suggested_filename))
            l=page.locator
            def deliver(kind):
                with page.expect_download() as dl:l("#"+kind+"Export").click()
                return Path(dl.value.path()).read_bytes()
            def select_status(status_id):
                l("#filter").select_option(status_id);l("#caseList button").first.click()
            def record(action,reason="",near=None):
                l("#decisionAction").select_option(action)
                if near is not None:l("#nearestPoint").select_option(near)
                if reason:l("#decisionReason").fill(reason)
                l("#recordDecision").click()
            l("#demo").click();l("#results").wait_for(state="visible")
            assert l("#geojsonExport").is_disabled()
            select_status("proposal_unique");record("accept_proposal","Explicit synthetic proposal review")
            select_status("blocked_conflict");record("unresolved","Conflicting direct synthetic values")
            select_status("nearby_review")
            l("#decisionAction").select_option("select_nearby")
            near=l("#nearestPoint option").all()[-1].get_attribute("value")
            record("select_nearby","Explicit review of synthetic unowned proximity",near)
            assert l("#geojsonExport").is_disabled()
            l("#confirmExport").check()
            synt=json.loads(deliver("json"));synt_geo=json.loads(deliver("geojson"))
            assert [x["properties"]["reviewed_type"] for x in synt_geo["features"]]==["office",None,"school"]
            assert synt["review"]["counts"]["accepted_unique"]==1 and synt["review"]["counts"]["selected_nearby"]==1
            page.screenshot(path=str(out/"01-synthetic-transfer.png"),full_page=True)

            l("#points").set_input_files(folder/"building-points.geojson");expect(l("#polygons")).to_be_enabled();l("#polygons").set_input_files(folder/"building-polygons-withheld.geojson");expect(l("#field")).to_be_enabled()
            l("#field").select_option("CONSTRUCTION_YEAR");l("#kind").select_option("numeric");l("#output").fill("reviewed_year")
            l("#semantics").select_option("representative");l("#radius").fill("0");l("#pointCrs").fill("");l("#polygonCrs").fill("")
            l("#sourceIdentity").select_option("DOITT_ID");l("#targetIdentity").select_option("DOITT_ID")
            l("#sourceObject").fill("NYC OTI BUILDING_P mapped representative building point")
            l("#targetObject").fill("NYC OTI BUILDING footprint, same producer")
            l("#meaning").fill("Recorded year construction completed; 0 or NULL unknown; sample contains no 0 or NULL values")
            l("#unit").fill("Calendar year");l("#time").fill("Same bounded NYC OTI published source snapshot; no independent measurement")
            assert not l("#compatibility").is_checked()
            l("#analyze").click();l("#status.error").wait_for(state="visible")
            assert l("#results").is_hidden()
            l("#compatibility").check();l("#analyze").click();l("#results").wait_for(state="visible")
            assert l("#geojsonExport").is_disabled()
            select_status("blocked_direct")
            assert "659631" in l("#detail").inner_text()
            assert "identity" in l("#detail").inner_text().lower()
            assert l("#decisionAction option[value='accept_proposal']").count()==0
            l("#detail [data-point-link]").first.click();l("#focusSelection").click()
            before=l("#map").evaluate("c=>c.toDataURL()");l("#zoomOut").click();after=l("#map").evaluate("c=>c.toDataURL()")
            assert before!=after
            record("unresolved","Conflicting stable DOITT_ID despite spatial containment; same-source review only")
            l("#caseList button").first.click();l("#focusSelection").click()
            page.screenshot(path=str(out/"02-real-identity-conflict-en.png"),full_page=True)
            l("#fitMap").click();select_status("proposal_unique");record("accept_proposal","Explicit compatible same-source record review")
            page.once("dialog",lambda d:d.accept());l("#acceptAll").click()
            l("#bulkReason").fill("No eligible identity-consistent direct evidence")
            page.once("dialog",lambda d:d.accept());l("#unresolvedAll").click()
            assert l("#geojsonExport").is_disabled();l("#confirmExport").check()
            page.screenshot(path=str(out/"03-real-reviewed-en.png"),full_page=True)
            evb=deliver("json");csvb=deliver("csv");geob=deliver("geojson")
            ev=json.loads(evb);geo=json.loads(geob)
            delivery={"evidence":ev,"geojson":geo,"csv":csvb.decode("utf8"),"decision_sha256":ev["review"]["sha256"],"geojson_sha256":ev["geojson_sha256"]}
            report=verify(ev["audit"],delivery,folder)
            saved=out/"verified-evidence.json";saved.write_bytes(evb)
            # Changing field invalidates prior audit and semantic declaration, even if later changed back.
            l("#field").select_option("BIN");assert not l("#compatibility").is_checked();assert l("#results").is_hidden();assert l("#geojsonExport").is_disabled()
            l("#field").select_option("CONSTRUCTION_YEAR");assert l("#results").is_hidden()
            l("#compatibility").check();l("#analyze").click();l("#results").wait_for(state="visible")
            assert not l("#confirmExport").is_checked();l("#confirmExport").check()
            assert deliver("json")==evb and deliver("csv")==csvb and deliver("geojson")==geob
            # Reopen actual delivered artifact with original files, independently recomputed on backend.
            page.goto(url+"/attribute-transfer")
            l("details:has(#reopen) > summary").click()
            l("#evidenceFile").set_input_files(saved);expect(l("#points")).to_be_enabled()
            l("#points").set_input_files(folder/"building-points.geojson");expect(l("#polygons")).to_be_enabled();l("#polygons").set_input_files(folder/"building-polygons-withheld.geojson");expect(l("#field")).to_be_enabled()
            l("#field").select_option("CONSTRUCTION_YEAR");l("#sourceIdentity").select_option("DOITT_ID");l("#targetIdentity").select_option("DOITT_ID")
            l("#compatibility").check();l("#reopen").click();l("#results").wait_for(state="visible")
            assert not l("#confirmExport").is_checked() and l("#geojsonExport").is_disabled()
            l("#lang").select_option("zh-CN");l("#confirmExport").check()
            assert deliver("json")==evb and deliver("csv")==csvb and deliver("geojson")==geob
            page.screenshot(path=str(out/"04-real-reopened-zh.png"),full_page=True)
            bad=json.loads(evb);bad["review"]["decisions"][0]["reason"]="tampered"
            badfile=out/"tampered-evidence.json";badfile.write_text(json.dumps(bad),encoding="utf8")
            l("#evidenceFile").set_input_files(badfile);expect(l("#compatibility")).to_be_enabled();l("#compatibility").check();l("#reopen").click();l("#status.error").wait_for(state="visible")
            assert l("#results").is_hidden() and l("#geojsonExport").is_disabled()
            count=len(downloads);l("#geojsonExport").dispatch_event("click");page.wait_for_timeout(100);assert len(downloads)==count
            # Duplicate JSON members cannot silently normalize in the browser.
            dup=out/"duplicate-source.geojson"
            dup.write_text((folder/"building-points.geojson").read_text(encoding="utf8").replace('"type":"FeatureCollection"','"type":"FeatureCollection","type":"FeatureCollection"'),encoding="utf8")
            l("#points").set_input_files(dup);expect(l("#field")).to_be_enabled();l("#field").select_option("CONSTRUCTION_YEAR");l("#sourceIdentity").select_option("DOITT_ID");l("#compatibility").check();l("#analyze").click();l("#status.error").wait_for(state="visible")
            assert "Duplicate JSON member" in l("#status").inner_text() and l("#results").is_hidden()
            # A source identity 1.0 and target identity 1 must not be normalized to the same ID by JS.
            page.goto(url+"/attribute-transfer");l("#lang").select_option("en")
            rp=out/"typed-point.geojson";rg=out/"typed-target.geojson"
            rp.write_text('{"type":"FeatureCollection","features":[{"type":"Feature","id":"P","properties":{"idv":1.0,"v":42},"geometry":{"type":"Point","coordinates":[10,10]}}]}',encoding="utf8")
            rg.write_text('{"type":"FeatureCollection","features":[{"type":"Feature","id":"T","properties":{"idv":1},"geometry":{"type":"Polygon","coordinates":[[[0,0],[20,0],[20,20],[0,20],[0,0]]]}}]}',encoding="utf8")
            l("#points").set_input_files(rp);expect(l("#polygons")).to_be_enabled();l("#polygons").set_input_files(rg);expect(l("#field")).to_be_enabled();l("#pointCrs").fill("EPSG:3857");l("#polygonCrs").fill("EPSG:3857");l("#field").select_option("v");l("#kind").select_option("numeric");l("#output").fill("reviewed");l("#sourceIdentity").select_option("idv");l("#targetIdentity").select_option("idv")
            for k,v in {"sourceObject":"Synthetic point","targetObject":"Synthetic target","meaning":"Explicit typed synthetic test","unit":"count","time":"Synthetic"}.items():l("#"+k).fill(v)
            l("#compatibility").check();l("#analyze").click();l("#results").wait_for(state="visible")
            detail=l("#detail").inner_text();assert "Identity conflict" in detail and "1.0" in detail and l("#decisionAction option[value='accept_proposal']").count()==0
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not requests,requests
            assert not errors,errors
            browser.close()
        report.update({"synthetic_nearby_explicit":True,"current_field_change_locked":True,"same_audit_recompute_preserves_decisions":True,"reopen_byte_identical":True,"tamper_rejected":True,"duplicate_json_rejected":True,"strict_raw_identity_type_preserved":True,"narrow_no_overflow":True,"external_requests":len(requests),"browser_errors":errors,"actual_ui":True})
        (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()
