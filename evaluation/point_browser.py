"""Run point review in the actual loopback browser UI; sources must be provided locally."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
def main():
    out=Path(sys.argv[1]).resolve(); source=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(out),"TMP":str(out)}
    for k in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"): env.pop(k,None)
    log=(out/"point-server.log").open("w",encoding="utf-8")
    port=8791; url=f"http://127.0.0.1:{port}"
    server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[]
    try:
        for i in range(50):
            try:
                with urlopen(url+"/point-review",timeout=1) as r:
                    assert r.status==200
                break
            except OSError: time.sleep(.25)
        else: raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            ctx=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            page=ctx.new_page()
            page.on("request",lambda req: requests.append(req.url) if not req.url.startswith(url+"/") else None)
            errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(url+"/point-review");page.locator("#demo").click()
            page.locator("#results").wait_for(state="visible")
            assert page.locator("#cards .card").count()==4
            assert not page.locator("#status").get_attribute("class")=="error"
            page.locator("#lang").select_option("zh-CN")
            assert "证据" in page.locator("h1").inner_text()
            page.locator("#detail textarea").fill("人工复核：合成案例")
            with page.expect_download() as dl: page.locator("#jsonExport").click()
            synthetic=json.loads(Path(dl.value.path()).read_text(encoding="utf8"))
            assert "人工复核" in str(synthetic["review_notes"])
            r=synthetic["result"];assert r["counts"]["interior_unique"]>=2 and r["counts"]["multiple_candidates"]>=1 and r["counts"]["no_candidate"]>=1
            page.screenshot(path=str(out/"01-synthetic-point-zh.png"),full_page=True)
            p=source/"osm-tagged-points.geojson";g=source/"nyc-primary.geojson";b=source/"osm-context.geojson"
            page.locator("#points").set_input_files(p);page.locator("#polygons").set_input_files(g)
            page.locator("#context").set_input_files(b);page.locator("#semantics").select_option("representative")
            page.locator("#radius").fill("0");page.locator("#analyze").click();page.locator("#results").wait_for(state="visible")
            with page.expect_download() as dl: page.locator("#jsonExport").click()
            actual=json.loads(Path(dl.value.path()).read_text(encoding="utf8"))["result"]
            with page.expect_download() as dl:page.locator("#csvExport").click()
            rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text(encoding="utf8"))))
            pp=json.loads(p.read_text(encoding="utf8"))["features"];gg=json.loads(g.read_text(encoding="utf8"))["features"]
            counts={"interior_unique":0,"boundary_unique":0,"multiple_candidates":0,"no_candidate":0}
            for f in pp:
                geom=shape(f["geometry"]);matches=[shape(v["geometry"]) for v in gg if shape(v["geometry"]).covers(geom)]
                status="no_candidate" if not matches else "multiple_candidates" if len(matches)>1 else "interior_unique" if matches[0].contains(geom) else "boundary_unique"
                counts[status]+=1
            assert all(actual["counts"][key]==v for key,v in counts.items()),(counts,actual["counts"])
            assert actual["counts"]["points_total"]==len(pp) and actual["counts"]["polygons_total"]==len(gg)
            assert len(rows)==sum(max(1,len(c["candidates"])) for c in actual["cases"])
            candidate_keys={v["polygon_key"] for v in actual["polygons"]}
            assert all(c["polygon_key"] in candidate_keys for pt in actual["cases"] for c in pt["candidates"])
            assert page.locator("#attribution").is_visible()
            assert "OpenStreetMap" in page.locator("#attribution").inner_text()
            assert page.locator("#osm").get_attribute("href").startswith("https://www.openstreetmap.org/#map=")
            page.locator("#filter").select_option("unmatched")
            page.screenshot(path=str(out/"02-real-nyc-point-zh.png"),full_page=True)
            page.locator("#filter").select_option("all");page.locator("#lang").select_option("en")
            page.screenshot(path=str(out/"03-real-nyc-point-en.png"),full_page=True)
            page.locator("#semantics").select_option("grid_centroid");page.locator("#analyze").click()
            page.locator("#status.error").wait_for(state="visible")
            assert not requests,requests
            assert not errors,errors
            browser.close()
        report={"synthetic":r["counts"],"actual":actual["counts"],"independent_counts":counts,"source_files_sha256":{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in (p,g,b)},"actual_result_sha256":actual["sha256"],"external_requests":len(requests),"browser_errors":errors,"candidate_csv_rows":len(rows)}
        (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
        print(json.dumps(report,indent=2))
    finally:
        server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()
