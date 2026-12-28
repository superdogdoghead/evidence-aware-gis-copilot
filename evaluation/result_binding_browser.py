"""Actual local browser acceptance for stale-result/export binding, no external traffic."""
import json, os, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
    out=Path(sys.argv[1]).resolve();point=Path(sys.argv[2]).resolve();area=Path(sys.argv[3]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(out),"TMP":str(out),"PYTHONUTF8":"1"}
    for k in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(k,None)
    log=(out/"binding-server.log").open("w",encoding="utf-8")
    port=8793;url=f"http://127.0.0.1:{port}";server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[];errors=[];downloads=[]
    try:
        for i in range(50):
            try:
                with urlopen(url+"/point-review",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            ctx=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            page=ctx.new_page()
            page.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("download",lambda d:downloads.append(d.suggested_filename))
            def export():
                with page.expect_download() as dl:page.locator("#jsonExport").click()
                return json.loads(Path(dl.value.path()).read_text(encoding="utf8"))
            def export_csv():
                with page.expect_download() as dl:page.locator("#csvExport").click()
                return Path(dl.value.path()).read_bytes()
            def wait_current():page.locator("#results").wait_for(state="visible");assert page.locator("#jsonExport").is_enabled();assert "Current evidence" in page.locator("#bindingTitle").inner_text()
            def stale(sha):
                assert page.locator("#results").is_hidden()
                assert page.locator("#jsonExport").is_disabled() and page.locator("#csvExport").is_disabled()
                assert "Historical" in page.locator("#bindingTitle").inner_text()
                assert sha in page.locator("#bindingText").inner_text()
                count=len(downloads);page.locator("#jsonExport").dispatch_event("click");page.locator("#csvExport").dispatch_event("click")
                page.wait_for_timeout(80);assert len(downloads)==count
            page.goto(url+"/point-review")
            page.locator("#points").set_input_files(point/"osm-tagged-points.geojson")
            page.locator("#polygons").set_input_files(point/"nyc-primary.geojson")
            page.locator("#semantics").select_option("representative");page.locator("#radius").fill("15")
            page.locator("#analyze").click();wait_current();original=export();point_csv=export_csv();sha=original["result"]["sha256"]
            page.locator("#detail textarea").fill("Retain point-note across stale A/B/A")
            page.locator("#semantics").select_option("grid_centroid");stale(sha)
            page.screenshot(path=str(out/"01-point-stale.png"),full_page=True)
            page.locator("#analyze").click();page.locator("#status.error").wait_for(state="visible");stale(sha)
            page.locator("#semantics").select_option("representative");stale(sha)
            page.locator("#radius").fill("20");stale(sha);page.locator("#radius").fill("15");stale(sha)
            page.locator("#analyze").click();wait_current();recovered=export()
            assert export_csv()==point_csv
            assert recovered["result"]==original["result"] and "Retain point-note" in str(recovered["review_notes"])
            page.locator("#detail textarea").fill("point-note retained after rejected replacement")
            page.locator("#radius").fill("30");stale(sha)
            page.once("dialog",lambda d:d.dismiss());page.locator("#analyze").click()
            page.wait_for_timeout(500);stale(sha)
            page.locator("#radius").fill("15");page.locator("#analyze").click();wait_current()
            assert "retained after rejected" in page.locator("#detail textarea").input_value()
            page.locator("#context").set_input_files(point/"osm-context.geojson");wait_current()
            page.locator("#lang").select_option("zh-CN");assert page.locator("#jsonExport").is_enabled()
            page.locator("#lang").select_option("en")
            # File selection (including same path) and CRS invalidate immediately.
            replacement=out/"same-data-new-file.geojson";replacement.write_bytes((point/"osm-tagged-points.geojson").read_bytes())
            page.locator("#points").set_input_files(replacement);stale(sha)
            page.locator("#pointCrs").fill("EPSG:4326");stale(sha)
            page.locator("#pointCrs").fill("");page.locator("#analyze").click();wait_current()
            assert export()["result"]["sha256"]==sha
            page.goto(url+"/area-allocation")
            page.locator("#source").set_input_files(area/"census-tracts.geojson")
            page.locator("#target").set_input_files(area/"voting-districts.geojson")
            page.locator("#field").select_option("POP100");page.locator("#confirm").check()
            page.locator("#analyze").click();wait_current();ao=export();area_csv=export_csv();ash=ao["result"]["sha256"]
            page.locator("#detail textarea").fill("Retain area-note across stale A/B/A")
            page.locator("#field").select_option("NAME");stale(ash)
            assert not page.locator("#confirm").is_checked()
            page.screenshot(path=str(out/"02-area-stale.png"),full_page=True)
            page.locator("#analyze").click();page.locator("#status.error").wait_for(state="visible");stale(ash)
            page.locator("#field").select_option("POP100");page.locator("#confirm").check();stale(ash)
            page.locator("#confirm").uncheck();stale(ash);page.locator("#confirm").check();stale(ash)
            page.locator("#analyze").click();wait_current();ar=export()
            assert export_csv()==area_csv
            assert ar["result"]==ao["result"] and "Retain area-note" in str(ar["review_notes"])
            page.locator("#detail textarea").fill("area-note after failed file")
            invalid=out/"invalid.geojson";invalid.write_text("invalid",encoding="utf8")
            page.locator("#source").set_input_files(invalid);page.locator("#status.error").wait_for(state="visible");stale(ash)
            page.locator("#source").set_input_files(area/"census-tracts.geojson");page.locator("#field").select_option("POP100");page.locator("#confirm").check();stale(ash)
            page.locator("#sourceCrs").fill("EPSG:4326");stale(ash);page.locator("#sourceCrs").fill("")
            page.locator("#analyze").click();wait_current()
            assert "area-note after failed file" in page.locator("#detail textarea").input_value()
            page.locator("#lang").select_option("zh-CN");assert page.locator("#jsonExport").is_enabled();assert export()["result"]["sha256"]==ash
            assert not requests,requests
            assert not errors,errors
            browser.close()
        report={"point_sha":sha,"area_sha":ash,"point_and_area_history_blocked":True,"exports_guarded":True,"aba_requires_rerun":True,"failed_run_history_preserved":True,"notes_preserved_same_sha":True,"replacement_cancel_preserves_notes":True,"invalid_file_blocked":True,"display_language_context_not_dirty":True,"external_requests":len(requests),"browser_errors":errors}
        (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()
