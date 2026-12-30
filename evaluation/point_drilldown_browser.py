"""Actual browser test for point/face drill-down; local public NYC inputs only."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parents[1]

def main():
    out=Path(sys.argv[1]).resolve(); source=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(out),"TMP":str(out),"PYTHONUTF8":"1"}
    for key in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):
        env.pop(key,None)
    port=8794;url=f"http://127.0.0.1:{port}"
    log=(out/"point-drilldown-server.log").open("w",encoding="utf8")
    server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[];errors=[];downloads=[]
    try:
        for _ in range(50):
            try:
                with urlopen(url+"/point-review",timeout=1) as response:
                    assert response.status==200
                break
            except OSError: time.sleep(.25)
        else: raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            context=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            page=context.new_page();page.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            page.on("pageerror",lambda e:errors.append(str(e)));page.on("download",lambda d:downloads.append(d.suggested_filename))
            page.goto(url+"/point-review")
            page.locator("#points").set_input_files(source/"osm-tagged-points.geojson")
            page.locator("#polygons").set_input_files(source/"nyc-primary.geojson")
            page.locator("#semantics").select_option("representative");page.locator("#radius").fill("0")
            page.locator("#analyze").click();page.locator("#results").wait_for(state="visible")
            def export():
                with page.expect_download() as dl:page.locator("#jsonExport").click()
                return json.loads(Path(dl.value.path()).read_text(encoding="utf8"))
            def map_state():
                return page.locator("#map").evaluate("m=>({...m.dataset})")
            def click_map(x,y):
                c=page.locator("#map");box=c.bounding_box();c.click(position={"x":x*box["width"]/1000,"y":y*box["height"]/530})
            base=export();result=base["result"];sha=result["sha256"]
            assert result["counts"]["points_total"]==102 and result["counts"]["polygons_valid"]==39
            assert result["counts"]["polygons_multiple_unique_interior_points"]==13
            # Independent brute-force spatial relation counts and face counts.
            pp=json.loads((source/"osm-tagged-points.geojson").read_text(encoding="utf8"))["features"]
            gg=json.loads((source/"nyc-primary.geojson").read_text(encoding="utf8"))["features"]
            polys=[shape(f["geometry"]) for f in gg];direct=[0]*len(polys)
            expected={"interior_unique":0,"boundary_unique":0,"multiple_candidates":0,"no_candidate":0}
            for f in pp:
                p=shape(f["geometry"]);hits=[i for i,g in enumerate(polys) if g.covers(p)]
                if len(hits)==1 and polys[hits[0]].contains(p):
                    expected["interior_unique"]+=1;direct[hits[0]]+=1
                else:expected["no_candidate" if not hits else "multiple_candidates" if len(hits)>1 else "boundary_unique"]+=1
            assert all(result["counts"][k]==v for k,v in expected.items())
            assert sum(n>1 for n in direct)==13
            # Actual context layer changes rendered bitmap and retains evidence.
            initial_canvas=page.locator("#map").evaluate("m=>m.toDataURL()")
            page.locator("#context").set_input_files(source/"osm-context.geojson");page.locator("#attribution").wait_for(state="visible")
            assert page.locator("#map").evaluate("m=>m.toDataURL()")!=initial_canvas
            assert "OpenStreetMap" in page.locator("#attribution").inner_text()
            assert export()["result"]["sha256"]==sha
            # Filter changes the bitmap and actual data-drawn marker classes.
            page.locator("#filter").select_option("unmatched")
            state=map_state();assert int(state["filteredPoints"])==expected["no_candidate"]
            assert int(state["contextPoints"])==102-expected["no_candidate"]
            assert page.locator("#caseList button").count()==expected["no_candidate"]
            assert page.evaluate("markerPositions.every(m=>m.visible===(result.cases.find(c=>c.point_key===m.key).status==='no_candidate'))")
            # Distinct gray and red pixel fills in actual canvas (isolated markers only).
            colors=page.evaluate('''()=>{let sample=flag=>{let m=markerPositions.find(m=>m.visible===flag&&m.x>10&&m.x<990&&m.y>10&&m.y<520&&markerPositions.every(n=>n===m||Math.hypot(n.x-m.x,n.y-m.y)>13));return m?Array.from(ctx.getImageData(Math.round(m.x),Math.round(m.y),1,1).data):null};return {visible:sample(true),context:sample(false)}}''')
            assert colors["visible"] and colors["context"],colors
            assert colors["visible"][:3]!=colors["context"][:3],colors
            page.screenshot(path=str(out/"01-unmatched-map.png"),full_page=True)
            # Map point click selects corresponding filtered list entry.
            marker=page.evaluate("markerPositions.find(m=>m.visible&&m.x>10&&m.x<990&&m.y>10&&m.y<520&&markerPositions.every(n=>n===m||Math.hypot(n.x-m.x,n.y-m.y)>13))")
            click_map(marker["x"],marker["y"]);assert map_state()["selectedPoint"]==marker["key"]
            assert page.locator(f"#caseList button[data-point-key='{marker['key']}']").get_attribute("aria-pressed")=="true"
            # Face row keyboard activation draws/locates and reveals exact point IDs/relations.
            face=next(p for p in result["polygons"] if p["point_counts_by_evidence"]["interior_unique"]>1)
            fkey=face["polygon_key"];button=page.locator(f"#faces button[data-face-key='{fkey}']")
            button.focus();button.press("Enter");assert map_state()["selectedFace"]==fkey
            assert button.get_attribute("aria-pressed")=="true"
            expected_keys={k for group in ("interior_unique","boundary_unique","multiple_candidates","nearest_candidate") for k in face["point_keys_by_evidence"][group]}
            actual_keys=set(page.locator("#faceDetail button[data-related-point]").evaluate_all("els=>els.map(e=>e.dataset.relatedPoint)"))
            assert actual_keys==expected_keys
            key=face["point_keys_by_evidence"]["interior_unique"][0]
            page.locator(f"#faceDetail button[data-related-point='{key}']").click()
            assert page.locator("#filter").input_value()=="all"
            assert map_state()["selectedPoint"]==key and map_state()["selectedFace"]==fkey
            assert "Interior" in page.locator(f"#detail button[data-candidate-face='{fkey}']").inner_text()
            page.locator("#detail textarea").fill("Owner note preserved across map navigation and stale state")
            page.locator(f"#detail button[data-candidate-face='{fkey}']").click()
            assert map_state()["selectedFace"]==fkey
            assert page.locator("#detail textarea").input_value().startswith("Owner note")
            page.screenshot(path=str(out/"02-face-drilldown.png"),full_page=True)
            # Map polygon hit without marker collision selects exact face table row.
            page.locator("#fit").click()
            hit=page.evaluate('''()=>{for(let y=15;y<515;y+=5)for(let x=15;x<985;x+=5){if(markerPositions.some(m=>m.visible&&Math.hypot(m.x-x,m.y-y)<14))continue;let hits=facePositions.filter(f=>ctx.isPointInPath(f.path,x,y,"evenodd"));if(hits.length===1&&hits[0].key!==selectedFace)return{x,y,key:hits[0].key}}return null}''')
            assert hit, "No isolated polygon interior found on actual canvas"
            click_map(hit["x"],hit["y"]);assert map_state()["selectedFace"]==hit["key"]
            assert page.locator(f"#faces button[data-face-key='{hit['key']}']").get_attribute("aria-pressed")=="true"
            # View controls: zoom, pan through drag, and reset fit. Data selection stays bound.
            page.locator("#fit").click();scale=float(map_state()["scale"]);center=page.evaluate("viewport.centerWgs()")
            page.locator("#zoomIn").click();assert float(map_state()["scale"])<scale
            c=page.locator("#map");c.scroll_into_view_if_needed();box=c.bounding_box();x=box["x"]+box["width"]*.5;y=box["y"]+box["height"]*.5
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+55,y+36,steps=6);page.mouse.up()
            assert page.evaluate("viewport.centerWgs()")!=center
            assert map_state()["selectedFace"]==hit["key"]  # drag did not select another item
            page.locator("#fit").click();assert abs(float(map_state()["scale"])-scale)<1e-8
            page.locator("#lang").select_option("zh-CN");assert page.evaluate("localStorage.getItem('gis-copilot-language')")=="zh-CN"
            assert page.locator("#faceDetail h3").inner_text()
            page.locator("#lang").select_option("en")
            # Existing history lock remains in force; stale result cannot export or select.
            if not page.locator("#radius").is_visible():page.locator("#workspaceSetupToggle").click()
            if not page.locator("#guidedAdvanced").evaluate("(e)=>e.open"):page.locator("#guidedAdvanced summary").click()
            page.locator("#radius").fill("10");assert page.locator("#results").is_hidden()
            assert page.locator("#jsonExport").is_disabled() and page.locator("#csvExport").is_disabled()
            count=len(downloads);page.locator("#jsonExport").dispatch_event("click");page.locator("#csvExport").dispatch_event("click");page.wait_for_timeout(80);assert len(downloads)==count
            page.locator("#radius").fill("0");assert page.locator("#results").is_hidden()
            page.locator("#analyze").click();page.locator("#results").wait_for(state="visible")
            recovered=export();assert recovered["result"]==result and recovered["review_notes"][key].startswith("Owner note")
            assert not requests,requests
            assert not errors,errors
            browser.close()
        report={"result_sha256":sha,"points":102,"faces":39,"multiple_direct_faces":13,"independent_counts":expected,
                "filter_bitmap_pixels":colors,"face_keys_exact":sorted(expected_keys),"map_point_click":True,"map_face_click":True,
                "keyboard_face_locate":True,"related_point_navigation":True,"zoom_pan_fit":True,"context_rendered":True,
                "stale_exports_blocked":True,"same_sha_note_preserved":True,"external_requests":len(requests),"browser_errors":errors}
        (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()

if __name__=="__main__":main()
