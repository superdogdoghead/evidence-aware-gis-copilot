"""Area drilldown acceptance in local Chromium with public data and a reference map."""
import argparse, csv, io, json, os, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("area",type=Path);p.add_argument("context",type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(a.out),"TMP":str(a.out),"PYTHONUTF8":"1"}
    for key in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(key,None)
    log=(a.out/"area-drilldown-server.log").open("w",encoding="utf8");url="http://127.0.0.1:8795";server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port","8795","--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                with urlopen(url+"/area-allocation",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Local server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"]);context=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True);page=context.new_page();external=[];errors=[]
            def route(r):
                if r.request.url.startswith(url+"/"):r.continue_()
                else:external.append(r.request.url);r.abort()
            context.route("**/*",route);page.on("pageerror",lambda e:errors.append(str(e)));l=page.locator
            page.goto(url+"/area-allocation");l("#source").set_input_files(a.area/"census-tracts.geojson");l("#target").set_input_files(a.area/"voting-districts.geojson");l("#field").select_option("POP100");l("#confirm").check();l("#analyze").click();l("#results").wait_for(state="visible")
            def export(which):
                with page.expect_download() as dl:l("#"+which+"Export").click()
                return Path(dl.value.path()).read_bytes()
            initial=json.loads(export("json"));csv0=export("csv");r=initial["result"];assert len(r["sources"])==2 and len(r["targets"])==4 and len(r["edges"])==7
            assert l("#caseList button").count()==2 and l("#targets button").count()==4
            l("#detail textarea").fill("Area source note for exact binding")
            target=max(r["targets"],key=lambda t:t["edge_count"]);key=target["target_key"]
            # Native keyboard selection of a target ID.
            b=l(f'#targets button[data-target-key="{key}"]');b.focus();b.press("Enter");assert b.get_attribute("aria-pressed")=="true" and page.evaluate("selectedTarget")==key
            edges=[e for e in r["edges"] if e["target_key"]==key];assert l("#detail [data-source-link]").count()==len(edges)
            assert all(l(f'#detail [data-source-link="{e["source_key"]}"]').count()==1 for e in edges)
            assert "Source uncovered residual" in l("#detail").inner_text()
            source=edges[0]["source_key"];l(f'#detail [data-source-link="{source}"]').click();assert page.evaluate("selected")==source and page.evaluate("selectedTarget") is None
            l("#backTarget").click();assert page.evaluate("selectedTarget")==key
            l("#context").set_input_files(a.context);l("#contextAttribution").wait_for();assert "132" in l("#contextStatus").inner_text()
            l("#fitMap").click();old=page.evaluate("viewport.zoomRatio()");l("#zoomIn").click();assert page.evaluate("viewport.zoomRatio()")>old
            centre=page.evaluate("viewport.centerWgs()");l("#map").scroll_into_view_if_needed();box=l("#map").bounding_box();page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]*.5);page.mouse.down();page.mouse.move(box["x"]+box["width"]*.5+55,box["y"]+box["height"]*.5+30,steps=6);page.mouse.up();assert page.evaluate("viewport.centerWgs()")!=centre and page.evaluate("selectedTarget")==key
            l("#fitMap").click();assert abs(page.evaluate("viewport.zoomRatio()")-1)<1e-8
            page.wait_for_timeout(400)
            # Actual canvas target hit away from source markers; click a real target interior.
            pt=page.evaluate("""()=>{for(const [k,p] of targetPaths){for(let x=30;x<canvas.width-30;x+=12)for(let y=30;y<canvas.height-30;y+=12){if(ctx.isPointInPath(p,x,y,'evenodd')&&markers.every(m=>Math.hypot(m[1]-x,m[2]-y)>22))return [k,x,y]}}return null}""");assert pt
            l("#map").scroll_into_view_if_needed();box=l("#map").bounding_box();page.mouse.click(box["x"]+pt[1]*box["width"]/1000,box["y"]+pt[2]*box["height"]/500);assert page.evaluate("selectedTarget")==pt[0]
            l("#focusSelection").click();assert l("#mapSelection").is_visible();l("#lang").select_option("zh-CN");assert l("#detail").inner_text().find("\u76ee\u6807\u9762\u8bc1\u636e")>=0
            page.screenshot(path=a.out/"area-target-drilldown-zh.png",full_page=True);l("#lang").select_option("en");page.screenshot(path=a.out/"area-target-drilldown-en.png",full_page=True)
            # Stale evidence lock must still suppress the result/detail and both exports. Context stays presentation-only.
            l("#sourceCrs").fill("EPSG:4326");assert not l("#results").is_visible() and l("#jsonExport").is_disabled() and l("#csvExport").is_disabled() and not l("#mapSelection").is_visible()
            l("#sourceCrs").fill("");assert not l("#results").is_visible();l("#analyze").click();l("#results").wait_for(state="visible")
            final=json.loads(export("json"));assert final["result"]==r and "Area source note for exact binding" in str(final["review_notes"]);assert export("csv")==csv0
            l("#clearContext").click();assert not l("#contextAttribution").is_visible();l("#fitMap").click();page.set_viewport_size({"width":390,"height":844});assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not external and not errors,(external,errors);browser.close()
            report={"exact_result_sha256":r["sha256"],"source_count":2,"target_count":4,"edges":7,"target_keyboard":True,"target_map_selection":True,"source_crosslink_and_back":True,"zoom_pan_fit":True,"context_features":132,"historical_lock_retained":True,"same_sha_note_and_csv_preserved":True,"external_requests":0,"browser_errors":errors}
            (a.out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()