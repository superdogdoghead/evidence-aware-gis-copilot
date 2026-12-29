"""Actual offline Chromium screenshots and grid→area delivery acceptance."""
import argparse
import json
import hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve

def main():
    p=argparse.ArgumentParser()
    p.add_argument("out",type=Path);p.add_argument("--baseline",required=True,type=Path)
    p.add_argument("--chromium",required=True,type=Path);p.add_argument("--samples",required=True,type=Path)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    root=Path(__file__).resolve().parents[1]
    errors=[];external=[];sizes={}
    with serve(a.baseline.resolve(),out) as base,serve(root,out) as new,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(a.chromium.resolve()),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        def start(url,route,width=1600,lang="en"):
            ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("dialog",lambda d:d.accept());page.goto(url+route);page.wait_for_load_state("networkidle")
            if lang=="zh-CN":page.locator("#language" if route=="/generic" else "#lang").select_option(lang)
            return ctx,page
        def size(page,label):
            info=page.evaluate("""()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,
                       typography:getComputedStyle(document.body).fontFamily,headerHeight:document.querySelector('header').offsetHeight})""")
            sizes[label]=info
            assert info["scrollWidth"]<=info["width"]+1,(label,info)
        def download(page,id,filename):
            with page.expect_download() as h:page.locator("#"+id).click()
            h.value.save_as(out/filename);return out/filename
        for tag,url in [("before",base),("after",new)]:
            for name,route in [("polygon","/generic"),("guided","/point-review?guided=1"),("area","/area-allocation"),("transfer","/attribute-transfer")]:
                ctx,page=start(url,route);l=page.locator
                # Same public input pair / synthetic example in both candidate and baseline modes.
                if name=="guided":
                    l("#guidedFiles").set_input_files([a.samples/"osm-tagged-points.geojson",a.samples/"nyc-primary.geojson"])
                    l("#guidedCards").wait_for(state="visible");l("#semantics").select_option("representative")
                    l("#analyze").click();l("#results").wait_for(state="visible")
                elif name in ["area","transfer"]:
                    l("#demo").click();l("#results").wait_for(state="visible")
                page.evaluate("window.scrollTo(0,0); document.querySelectorAll('aside, #results').forEach(e=>e.scrollTop=0)");size(page,tag+"-"+name)
                page.screenshot(path=out/(tag+"-"+name+".png"))
                if tag=="after":assert l('a[href="/grid-support"]').count()==1
                ctx.close()
        ctx,page=start(new,"/grid-support");l=page.locator
        l("#demo").click();assert l("#run").is_disabled();l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible")
        assert l("#count").inner_text()=="4"
        size(page,"grid-desktop");page.screenshot(path=out/"grid-desktop.png")
        support=download(page,"support","support.geojson");evidence=download(page,"evidence","evidence.json")
        doc=json.loads(support.read_text());e=json.loads(evidence.read_text())
        assert sum(f["properties"]["population"] for f in doc["features"])==150 and e["cell_count"]==4
        assert e["rows"][0]["native_bounds_xy"]==[4321000,3210000,4321100,3210100]
        # Also import actual file bytes rather than only the built-in synthetic demo.
        points=out/"input-grid-points.geojson"
        point_doc={"type":"FeatureCollection","crs":doc["crs"],"features":[{"type":"Feature","id":f["id"],"properties":f["properties"],"geometry":{"type":"Point","coordinates":row["source_xy"]}} for f,row in zip(doc["features"],e["rows"])]}
        points.write_text(json.dumps(point_doc,indent=2),encoding="utf-8")
        l("#source").set_input_files(points);page.get_by_text(points.name,exact=True).wait_for()
        assert l("#support").is_disabled();l("#run").click();l("#results").wait_for(state="visible")
        imported=download(page,"evidence","imported-evidence.json")
        assert json.loads(imported.read_text())["source_raw_sha256"]==hashlib.sha256(points.read_bytes()).hexdigest()
        l("#size").fill("101");assert l("#support").is_disabled();l("#run").click();l("#status").wait_for()
        page.get_by_text("Blocked:",exact=False).wait_for(state="visible");assert l("#results").is_hidden()
        page.locator('a[href="/area-allocation"]').first.click();page.wait_for_load_state("networkidle")
        target=out/"target.geojson";target.write_text(json.dumps({**doc,"features":[doc["features"][0]]}))
        l("#source").set_input_files(support);l("#target").set_input_files(target);l("#field").select_option("population");l("#confirm").check();l("#analyze").click();l("#results").wait_for(state="visible")
        area=download(page,"jsonExport","grid-allocation.json");r=json.loads(area.read_text())["result"]
        assert abs(r["targets"][0]["allocated"]-45)<1e-8
        assert abs(sum(s["residual"] for s in r["sources"])-105)<1e-8
        page.screenshot(path=out/"grid-to-area.png");ctx.close()
        for name,route in [("polygon","/generic"),("guided","/point-review?guided=1"),("area","/area-allocation"),("transfer","/attribute-transfer"),("grid","/grid-support")]:
            ctx,page=start(new,route,390,"zh-CN");size(page,"mobile-"+name)
            if name=="grid":
                l=page.locator;l("#demo").click();l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");size(page,"mobile-grid-result")
            page.screenshot(path=out/("mobile-"+name+".png"));ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    report={"sizes":sizes,"grid_cells":4,"grid_total":150,"area_allocated":45,"area_residual":105,
            "raw_uploaded_file_sha_verified":True,"input_change_locks_exports":True,"off_grid_blocks":True,"local_only":True,"external_requests":external,"browser_errors":errors,
            "scope":"Real Chromium; original public point/footprint input and synthetic grid/area/transfer. No accuracy or human productivity claim."}
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
