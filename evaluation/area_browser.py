"""Browser acceptance with analytical synthetic data and official Census 2020 areas."""
import csv, hashlib, io, json, os, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform
ROOT=Path(__file__).resolve().parents[1]
def main():
    out=Path(sys.argv[1]).resolve(); data=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(out),"TMP":str(out),"PYTHONUTF8":"1"}
    for k in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(k,None)
    log=(out/"area-server.log").open("w",encoding="utf-8")
    port=8792; url=f"http://127.0.0.1:{port}"; server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[]
    try:
        for i in range(50):
            try:
                with urlopen(url+"/area-allocation",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True);ctx=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            page=ctx.new_page();errors=[]
            page.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url+"/generic")
            with ctx.expect_page() as p:page.locator('a[href="/area-allocation"]').click()
            page=p.value;page.wait_for_load_state();page.on("pageerror",lambda e:errors.append(str(e)));page.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            page.locator("#demo").click();page.locator("#results").wait_for(state="visible")
            page.locator("#lang").select_option("zh-CN")
            page.locator("#detail textarea").fill("解析合成例：保留未覆盖人口")
            with page.expect_download() as dl:page.locator("#jsonExport").click()
            synth=json.loads(Path(dl.value.path()).read_text(encoding="utf8"));r=synth["result"]
            assert "解析合成例" in str(synth["review_notes"])
            assert abs(r["totals"]["source_total"]-160)<1e-8
            assert abs(r["totals"]["allocated_total"]-130)<1e-5,r["totals"]
            assert abs(r["totals"]["residual_total"]-30)<1e-5
            assert r["counts"]["zero_value_sources"]==1 and abs(r["totals"]["conservation_error"])<=r["totals"]["tolerance"]
            page.screenshot(path=str(out/"01-area-synthetic-zh.png"),full_page=True)
            source=data/"census-tracts.geojson";target=data/"voting-districts.geojson"
            page.locator("#source").set_input_files(source);page.locator("#target").set_input_files(target)
            page.locator("#field").select_option("POP100")
            page.locator("#analyze").click();page.locator("#status.error").wait_for(state="visible")
            page.locator("#confirm").check();page.locator("#analyze").click();page.locator("#results").wait_for(state="visible")
            with page.expect_download() as dl:page.locator("#jsonExport").click()
            actual=json.loads(Path(dl.value.path()).read_text(encoding="utf8"))["result"]
            with page.expect_download() as dl:page.locator("#csvExport").click()
            rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text(encoding="utf8"))))
            sf=json.loads(source.read_text(encoding="utf8"))["features"];tf=json.loads(target.read_text(encoding="utf8"))["features"]
            # Independent brute force in recorded equal-area CRS; no backend intersection functions.
            convert=Transformer.from_crs("EPSG:4326",CRS.from_user_input(actual["metadata"]["area_crs"]),always_xy=True).transform
            sg=[transform(convert,shape(x["geometry"])) for x in sf];tg=[transform(convert,shape(x["geometry"])) for x in tf]
            expected=[]
            for i,s in enumerate(sg):
                for j,t in enumerate(tg):
                    area=s.intersection(t).area
                    if area>0:expected.append((i,j,area,area/s.area,area/s.area*sf[i]["properties"]["POP100"]))
            assert len(expected)==len(actual["edges"])==7
            assert sum(x["properties"]["POP100"] for x in sf)==actual["totals"]["source_total"]==8415
            assert abs(sum(x[4] for x in expected)-actual["totals"]["allocated_total"])<1e-6
            assert abs(actual["totals"]["source_total"]-actual["totals"]["allocated_total"]-actual["totals"]["residual_total"])<1e-6
            assert len(rows)==7 and all(x["row_type"]=="edge" for x in rows)
            # All edge IDs refer to included source and target evidence.
            sk={v["source_key"] for v in actual["sources"]};tk={v["target_key"] for v in actual["targets"]}
            assert all(x["source_key"] in sk and x["target_key"] in tk for x in rows)
            page.locator("#filter").select_option("residual")
            page.screenshot(path=str(out/"02-area-real-zh.png"),full_page=True)
            page.locator("#lang").select_option("en")
            page.screenshot(path=str(out/"03-area-real-en.png"),full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            # Deliberately duplicate a target within source: block run, never return false full totals.
            duplicate=json.loads(target.read_text(encoding="utf8")); duplicate["features"].append({**duplicate["features"][0],"id":"overlap-test"})
            path=out/"overlap-test.geojson";path.write_text(json.dumps(duplicate),encoding="utf8")
            page.locator("#target").set_input_files(path);page.locator("#analyze").click();page.locator("#status.error").wait_for(state="visible")
            assert not page.locator("#results").is_visible()
            assert "overlap" in page.locator("#status").inner_text().lower()
            assert not requests,requests
            assert not errors,errors
            browser.close()
        result={"synthetic":r["totals"],"actual":actual["totals"],"counts":actual["counts"],"actual_sha256":actual["sha256"],"independent_allocated":sum(x[4] for x in expected),"source_files_sha256":{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in (source,target)},"external_requests":len(requests),"browser_errors":errors,"csv_rows":len(rows)}
        (out/"report.json").write_text(json.dumps(result,indent=2),encoding="utf8")
        print(json.dumps(result,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()
