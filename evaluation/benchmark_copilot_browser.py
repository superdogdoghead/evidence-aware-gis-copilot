"""Scripted Copilot GUI benchmark, not human task time or operator usability evidence.
Use fixed public NYC inputs, a fresh browser context for each repetition and a
fresh ephemeral loopback server. Browser launch, independent validation and image
capture are outside timed semantic-task stages; file selection emulates the picker.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
from playwright.sync_api import sync_playwright
from pyproj import CRS, Transformer
from shapely import transform
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inspector_bridge import Bridge,Session,Workspace
from evaluation.review_gpkg_browser import inspect_gpkg


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def independent_point(result,points,polygons,radius):
    p=[shape(f["geometry"]) for f in json.loads(points.read_text(encoding="utf8"))["features"]]
    g=[shape(f["geometry"]) for f in json.loads(polygons.read_text(encoding="utf8"))["features"]]
    # Native polygon CRS predicates, metric distance only for unmatched points.
    project=Transformer.from_crs("EPSG:4326",CRS.from_user_input(result["metadata"]["distance_crs"]),always_xy=True).transform
    gm=[transform(v,project,interleaved=False) for v in g]
    counts={k:0 for k in ("interior_unique","boundary_unique","multiple_candidates","nearest_candidate","no_candidate")};edges=0
    for geometry,case in zip(p,result["cases"],strict=True):
        covers=[j for j,v in enumerate(g) if v.covers(geometry)]
        if covers:
            status="multiple_candidates" if len(covers)>1 else "interior_unique" if g[covers[0]].contains(geometry) else "boundary_unique"
            expected={result["polygons"][j]["polygon_key"]:("interior" if g[j].contains(geometry) else "boundary",0.) for j in covers}
        else:
            point=transform(geometry,project,interleaved=False);ds=[point.distance(v) for v in gm]
            expected={result["polygons"][j]["polygon_key"]:("within_radius",d) for j,d in enumerate(ds) if radius>0 and d<=radius}
            status="nearest_candidate" if expected else "no_candidate"
        assert case["status"]==status,(case["point_key"],case["status"],status)
        observed={e["polygon_key"]:(e["relation"],e["distance_m"]) for e in case["candidates"]}
        assert observed.keys()==expected.keys(),case["point_key"]
        for k,(relation,dist) in expected.items():
            assert observed[k][0]==relation and abs(observed[k][1]-dist)<=1e-6,(k,observed[k],relation,dist)
        counts[status]+=1;edges+=len(expected)
    assert all(result["counts"][k]==v for k,v in counts.items())
    return {"counts":counts,"edges":edges,"points":len(p),"polygons":len(g),"distance_crs":result["metadata"]["distance_crs"]}


def independent_area(result,source,target):
    sf=json.loads(source.read_text(encoding="utf8"))["features"];tf=json.loads(target.read_text(encoding="utf8"))["features"]
    convert=Transformer.from_crs("EPSG:4326",CRS.from_user_input(result["metadata"]["area_crs"]),always_xy=True).transform
    sg=[transform(shape(f["geometry"]),convert,interleaved=False) for f in sf];tg=[transform(shape(f["geometry"]),convert,interleaved=False) for f in tf];edges={}
    for i,s in enumerate(sg):
        for j,t in enumerate(tg):
            area=s.intersection(t).area
            if area>0:edges[(result["sources"][i]["source_key"],result["targets"][j]["target_key"])]=(area,area/s.area,area/s.area*sf[i]["properties"]["POP100"])
    assert len(edges)==len(result["edges"])==7
    for e in result["edges"]:
        a,w,v=edges[(e["source_key"],e["target_key"])];assert abs(a-e["intersection_area_m2"])<1e-6 and abs(w-e["weight"])<1e-9 and abs(v-e["allocation"])<1e-6
    source_total=sum(f["properties"]["POP100"] for f in sf);allocated=sum(v[2] for v in edges.values());residual=source_total-allocated
    assert source_total==8415==result["totals"]["source_total"] and abs(allocated-result["totals"]["allocated_total"])<1e-6 and abs(residual-result["totals"]["residual_total"])<1e-6 and abs(result["totals"]["conservation_error"])<=result["totals"]["tolerance"]
    return {"source_total":source_total,"allocated":allocated,"residual":residual,"edges":len(edges),"area_crs":result["metadata"]["area_crs"]}


def logical_gpkg(path):
    # Compare business tables row content, not SQLite page allocation or GPKG timestamps.
    with sqlite3.connect(path) as db:
        tables=[v[0] for v in db.execute("SELECT table_name FROM gpkg_contents ORDER BY table_name")];return {t:db.execute(f'SELECT * FROM "{t}" ORDER BY 1').fetchall() for t in tables}


def trial(browser,mode,rep,out,files):
    events=[];stage_ms={};stage="";external=[];errors=[];out.mkdir(parents=True,exist_ok=True)
    def intent(label,fn):
        start=perf_counter();value=fn();events.append({"stage":stage,"intent":label,"elapsed_ms":round((perf_counter()-start)*1000,3)});return value
    def timed(name,fn):
        nonlocal stage;stage=name;start=perf_counter();v=fn();stage_ms[name]=round((perf_counter()-start)*1000,3);return v
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server:
        Thread(target=server.serve_forever,daemon=True).start();ctx=browser.new_context(viewport={"width":1500,"height":1000},accept_downloads=True);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept());l=page.locator
        def route(r):
            if r.request.url.startswith(server.origin+"/"):r.continue_()
            else:external.append(r.request.url);r.abort()
        ctx.route("**/*",route)
        def current():l("#results").wait_for(state="visible");assert l("#gpkgExport").is_enabled()
        def stale():assert not l("#results").is_visible() and l("#gpkgExport").is_disabled()
        def select(id,value,label):intent(label,lambda:l("#"+id).select_option(value))
        def fill(id,value,label):intent(label,lambda:l("#"+id).fill(value))
        def click(id,label):intent(label,lambda:l("#"+id).click())
        def upload(id,path,label):intent(label,lambda:l("#"+id).set_input_files(path))
        def upload_area(left,right):
            upload("source",left,"select source regions");page.wait_for_function("() => !document.getElementById('target').disabled")
            upload("target",right,"select target polygons");page.wait_for_function("() => !document.getElementById('source').disabled")
        def bind_sources(left,right):
            if mode=="point":upload("points",left,"select source points");upload("polygons",right,"select target polygons")
            else:upload_area(left,right)
        def calculate():click("analyze","run current configuration");current()
        def download(button,name):
            def dl():
                with page.expect_download() as save:l("#"+button).click()
                path=out/name;save.value.save_as(path);current();return path
            return intent("download "+name,dl)
        def select_project(path):
            selector="#projectTools" if mode=="point" else "#projectPanel"
            intent("open project panel",lambda:l(selector+" summary").click() if not l(selector).evaluate("e=>e.open") else None)
            upload("projectFile" if mode=="point" else "project",path,"choose saved project manifest")
            l("#cancelProject" if mode=="point" else "#projectActions").wait_for(state="visible");stale()
        def verify():click("verifyProject","verify and reopen saved audit");current()
        primary,comparison=files;route_name="/point-review" if mode=="point" else "/area-allocation";note="Benchmark review: candidate evidence only" if mode=="point" else "Benchmark review: uniform area estimate";key="point-000002" if mode=="point" else "source-000001"
        try:
            def first():
                intent("open workspace",lambda:page.goto(server.origin+route_name));bind_sources(primary,comparison)
                if mode=="point":select("semantics","representative","select representative source semantics");fill("radius","0","set exact-only radius 0 m")
                else:select("field","POP100","select additive POP100");intent("confirm additive semantics",lambda:l("#confirm").check())
                calculate();return page.evaluate("result")
            r0=timed("open_configure_run",first)
            if mode=="point":
                (out/"radius-0-result.json").write_text(json.dumps(r0,indent=2),encoding="utf8");exact=independent_point(r0,*files,0);assert exact["counts"]["interior_unique"]==47 and exact["counts"]["no_candidate"]==55
                # The same public inputs, changed radius, explicitly rerun; no auto assignment.
                def nearby():fill("radius","25","set all-nearby radius 25 m");stale();calculate();return page.evaluate("result")
                r=timed("radius_25_rerun",nearby);independent={"radius_0":exact,"radius_25":independent_point(r,*files,25)};expected=(102,39,independent["radius_25"]["edges"])
            else:r=r0;independent=independent_area(r,*files);expected=(2,4,7)
            def review():
                selector=f'#caseList button[data-{"point" if mode=="point" else "source"}-key="{key}"]';intent("select fixed review case",lambda:l(selector).click());intent("write fixed review note",lambda:l("#detail textarea").fill(note));selector="#detail [data-candidate-face]" if mode=="point" else "#detail [data-target-link]";intent("inspect related target polygon",lambda:l(selector).first.click());
                if mode=="area":click("focusSelection","locate selected target on map")
                return page.evaluate("selectedFace" if mode=="point" else "selectedTarget")
            secondary=timed("case_review",review);assert secondary
            def deliver():
                project=download("projectSave" if mode=="point" else "saveProject","project.json");gpkg=download("gpkgExport","original.gpkg");evidence=download("jsonExport","original.json");csv_file=download("csvExport","original.csv");return project,gpkg,evidence,csv_file
            project,gpkg,evidence,csv0=timed("save_and_download",deliver);manifest=json.loads(project.read_text(encoding="utf8"));assert manifest["review_notes"][key]==note and manifest["audit_sha256"]==r["sha256"] and manifest["ui"]["secondary"]==secondary;gpkg_check=inspect_gpkg(gpkg,mode,expected,r["sha256"],note)
            def reopen():
                intent("reload workspace",page.reload);select_project(project);bind_sources(primary,comparison)
                if mode=="area":intent("confirm additive semantics on rebind",lambda:l("#confirm").check())
                verify();assert page.evaluate("result.sha256")==r["sha256"] and page.evaluate("notes")[key]==note and page.evaluate("selectedFace" if mode=="point" else "selectedTarget")==secondary
                out_gpkg=download("gpkgExport","reopened.gpkg");out_json=download("jsonExport","reopened.json");out_csv=download("csvExport","reopened.csv");return out_gpkg,out_json,out_csv
            g2,j2,c2=timed("reload_rebind_reexport",reopen)
            assert logical_gpkg(gpkg)==logical_gpkg(g2) and evidence.read_bytes()==j2.read_bytes() and csv0.read_bytes()==c2.read_bytes()
            page.screenshot(path=out/"verified-reopen.png")
            # Negative checks excluded from successful-task times, measured separately.
            def negative():
                if mode=="point":fill("radius","26","alter active radius");stale();fill("radius","25","restore radius without rerun");stale()
                else:select("field","NAME","alter active source field");stale();select("field","POP100","restore field without rerun");stale()
                intent("reload for wrong-source check",page.reload);select_project(project)
                if mode=="point":bind_sources(comparison,comparison)
                else:
                    # Deliberately changed public-source copy only for a negative test, not a new factual source.
                    altered=json.loads(primary.read_text(encoding="utf8"));altered["features"][0]["properties"]["POP100"]+=1;wrong=out/"negative-altered-source.geojson";wrong.write_text(json.dumps(altered),encoding="utf8");bind_sources(wrong,comparison);intent("confirm additive semantics on wrong source",lambda:l("#confirm").check())
                click("verifyProject","attempt wrong source verification")
                l("#status.error" if mode=="point" else "#projectStatus.error").wait_for();stale();return "wrong_source_recompute_blocked"
            blocked=timed("negative_checks",negative)
            assert not external and not errors and server.session.attempted==0,(external,errors)
            success_stages=[k for k in stage_ms if k!="negative_checks"];metrics={"mode":mode,"repetition":rep,"stages_ms":stage_ms,"successful_task_ms":round(sum(stage_ms[k] for k in success_stages),3),"successful_semantic_intents":sum(e["stage"]!="negative_checks" for e in events),"negative_semantic_intents":sum(e["stage"]=="negative_checks" for e in events),"events":events,"independent":independent,"review_case":key,"review_note":note,"secondary":secondary,"current_sha256":r["sha256"],"gpkg":gpkg_check,"reopen_equal":{"gpkg_business_tables":True,"json":True,"csv":True,"note":True,"sha":True},"negative":blocked,"external_requests":0,"browser_errors":errors,"api_attempted":0};(out/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf8");return metrics
        finally:ctx.close();server.shutdown()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("point",type=Path);p.add_argument("area",type=Path);p.add_argument("--reps",type=int,default=3);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    point=(a.point/"osm-tagged-points.geojson",a.point/"nyc-primary.geojson");area=(a.area/"census-tracts.geojson",a.area/"voting-districts.geojson")
    rows=[];with_env={"commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),"tree":subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=ROOT,text=True).strip(),"platform":platform.platform(),"python":platform.python_version(),"condition":"Headless local Chromium; fresh context and ephemeral loopback server per repetition; shared browser process; automated actions via Playwright. Stages include task action/wait/output I/O; no browser startup, screenshot, independent validation or human cognitive/time claim. Negative checks separately timed. Warm OS cache possible; no outlier exclusion."}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"]);with_env["browser"]=browser.version
        for i in range(1,a.reps+1):
            for mode,data in [("point",point),("area",area)]:
                metrics=trial(browser,mode,i,a.out/f"{mode}-{i}",data);rows.append(metrics);print(mode,i,metrics["successful_task_ms"],flush=True)
        browser.close()
    summary={}
    for mode in ("point","area"):
        rr=[r for r in rows if r["mode"]==mode];t=[r["successful_task_ms"] for r in rr];stages={k:[r["stages_ms"][k] for r in rr] for k in rr[0]["stages_ms"]};summary[mode]={"task_ms":{"median":statistics.median(t),"range":[min(t),max(t)],"all":t},"stages_ms":{k:{"median":statistics.median(v),"range":[min(v),max(v)],"all":v} for k,v in stages.items()},"successful_semantic_intents":[r["successful_semantic_intents"] for r in rr],"negative_semantic_intents":[r["negative_semantic_intents"] for r in rr],"independent":rr[0]["independent"],"source_hashes":{p.name:digest(p) for p in (point if mode=="point" else area)},"exact_current_shas":[r["current_sha256"] for r in rr]}
    report={"conditions":with_env,"results":summary,"trials":rows};(a.out/"benchmark-copilot-report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(summary,indent=2))

if __name__=="__main__":main()