"""Real browser acceptance of offline geographic reference context, using public NYC data."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import sys
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inspector_bridge import Bridge,Session,Workspace
from evaluation.g52_browser import load_layers


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("samples",type=Path);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"])
        context=browser.new_context(viewport={"width":1440,"height":960},accept_downloads=True)
        external=[]
        def route(r):
            if r.request.url.startswith(server.origin+"/"):r.continue_()
            else:external.append(r.request.url);r.abort()
        context.route("**/*",route)
        page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)));l=page.locator
        try:
            page.goto(server.origin+"/generic");page.get_by_text("Choose two local polygon sources",exact=False).wait_for()
            assert l("a[href='/point-review']").count()==1
            load_layers(page,a.samples/"nyc-primary.geojson",a.samples/"osm-reference.geojson")
            l("#checkSpatial").click();l("body:not([inert])").wait_for();l("#openOsmLocation").wait_for()
            original=page.evaluate("view.project.snapshot.sha256")
            assert page.evaluate("view.project.snapshot.result.cases.length")==40
            assert "-74.00" in l("#mapLocation").inner_text()
            assert "openstreetmap.org/?mlat=40.67" in l("#openOsmLocation").get_attribute("href")
            assert not page.evaluate("!!localReference")
            assert "What you can analyse now" in l("#side").inner_text()
            page.screenshot(path=a.out/"00-no-reference.png")
            l("#referencePanel summary").click();l("#referenceFile").set_input_files(a.samples/"osm-context.geojson")
            l("#canvas[data-reference-features='132']").wait_for(timeout=10000)
            assert l("#referenceCredit").is_visible() and "132" in l("#referenceStatus").inner_text()
            assert page.evaluate("view.project.snapshot.sha256")==original
            assert page.evaluate("localReference.lines.some(l=>l.name&&l.name.includes('Street'))")
            l("#referencePanel summary").click();l("#focusMap").click();page.wait_for_timeout(350)
            page.screenshot(path=a.out/"01-public-nyc-reference-en.png")
            l("#language").select_option("zh-CN");page.wait_for_timeout(200)
            assert "中心经度" in l("#mapLocation").inner_text() and "当前可以分析什么" in l("#side").inner_text()
            assert l("a[href='/point-review']").inner_text()=="点与面对应审核"
            page.screenshot(path=a.out/"02-public-nyc-reference-zh.png")
            l("#referencePanel summary").click();l("#referenceVisible").uncheck();assert not l("#referenceCredit").is_visible();l("#referenceVisible").check();assert l("#referenceCredit").is_visible()
            l("#referenceClear").click();assert not page.evaluate("!!localReference") and not l("#referenceCredit").is_visible()
            assert page.evaluate("view.project.snapshot.sha256")==original and not errors and not external and server.session.attempted==0,(errors,external)
            (a.out/"report.json").write_text(json.dumps({"snapshot":original,"context_features":132,"external_requests":external,"api_attempted":server.session.attempted,"browser_errors":errors,"checks":"Location, imported licensed OSM context, bilingual UI, toggling/removal, unchanged snapshot"},indent=2),encoding="utf8")
            print("REFERENCE BROWSER PASS: 132 local context features; genuine data, bilingual UI, unchanged snapshot; zero external requests")
        finally:browser.close();server.shutdown()

if __name__=="__main__":main()