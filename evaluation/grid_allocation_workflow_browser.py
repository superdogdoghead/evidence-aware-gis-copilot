'''Actual browser acceptance of one-session checked grid -> allocation.'''
import argparse
import csv
import hashlib
import json
from pathlib import Path
import math
import sys
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"tests"))
from test_grid_allocation_workflow import inputs

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def close(a,b,tol=1e-5):assert math.isclose(a,b,abs_tol=tol,rel_tol=1e-8),(a,b)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("out",type=Path);parser.add_argument("--chromium",type=Path,required=True);args=parser.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    uniform=inputs();weighted=inputs(single=True);aux=json.loads(weighted["target_raw"]);aux["features"][0]["id"]="A1";aux["features"][0]["properties"]={}
    weighted["ancillary_raw"]=json.dumps(aux)
    files={}
    for name,p in (("uniform",uniform),("auxiliary",weighted)):
        paths=[]
        for key in ("grid_raw","target_raw","ancillary_raw"):
            if p[key] is not None:
                f=out/(name+"-"+key+".geojson");f.write_bytes(p[key].encode("utf-8"));paths.append(f)
        files[name]=paths
    errors=[];external=[];sizes={};results={}
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(args.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        def start(width=1600,lang="en"):
            ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/generic");page.wait_for_load_state("networkidle");page.locator("#gridWorkflowEntry").click();page.wait_for_load_state("networkidle");assert page.url==url+"/grid-support?workflow=1"
            if lang=="zh-CN":page.locator("#lang").select_option(lang)
            return ctx,page
        def size(page,label):
            info=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})");sizes[label]=info;assert info["scrollWidth"]<=info["width"]+1,(label,info)
        def download(page,id,fn):
            with page.expect_download() as h:page.locator("#"+id).click()
            h.value.save_as(out/fn);return out/fn
        def grid(page,p,f):
            l=page.locator;l("#source").set_input_files(f);page.get_by_text(f.name,exact=True).wait_for()
            for id,k in (("crs","crs"),("size","size_m"),("originX","origin_x"),("originY","origin_y"),("metadata","metadata_reference")):l("#"+id).fill(p["grid_config"][k])
            l("#position").select_option(p["grid_config"]["position"]);assert l("#run").is_disabled();l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible")
        def direct(page,paths,method):
            l=page.locator;original_url=page.url;l("#flowStart").click();l("#flowSetup").wait_for(state="visible")
            assert page.url==original_url and l("#gridSetup").is_hidden()
            # The checked source is already displayed; only target/aux input exists in this stage.
            assert l("#flowSetup input[type=file]").count()==3
            l("#flowTarget").set_input_files(paths[1]);page.get_by_text(paths[1].name,exact=True).wait_for()
            l("#flowField").select_option("people");l("#flowUnit").fill("people");l("#flowMethod").select_option(method)
            if method=="auxiliary":
                l("#flowAux").set_input_files(paths[2]);page.get_by_text(paths[2].name,exact=True).wait_for()
                l("#flowWeightMode").select_option("mask");l("#flowCoverage").select_option("documented_outside_zero");l("#flowAuxReference").fill("Synthetic support mask; outside is explicitly zero")
            assert l("#flowRun").is_disabled();l("#flowConfirm").check();assert l("#flowRun").is_enabled();l("#flowRun").click();l("#flowOutcome").wait_for(state="visible")
        def verify_artifacts(page,n):
            ef=download(page,"flowEvidence",n+"-evidence.json");gf=download(page,"flowGeo",n+"-target.geojson");cf=download(page,"flowCSV",n+"-allocation.csv");sf=download(page,"flowSupport",n+"-support.geojson")
            r=json.loads(ef.read_text(encoding="utf-8"))
            assert r["artifact_sha256"]=={"support_geojson":digest(sf),"target_geojson":digest(gf),"allocation_csv":digest(cf)}
            assert r["grid_binding"]["source_raw_sha256"]==digest(files[n][0]) and r["target_raw_sha256"]==digest(files[n][1])
            assert r["grid_binding"]["support_canonical_sha256"]==digest(sf)
            geo=json.loads(gf.read_text(encoding="utf-8"));csvrows=list(csv.DictReader(cf.open(encoding="utf-8")))
            assert all(f["properties"]["audit_sha256"]==r["downstream_sha256"] for f in geo["features"]) and all(row["audit_sha256"]==r["downstream_sha256"] for row in csvrows)
            return r,ef
        ctx,page=start();l=page.locator;grid(page,uniform,files["uniform"][0])
        standalone=download(page,"support","standalone-grid.geojson");standalone_e=download(page,"evidence","standalone-grid-evidence.json")
        direct(page,files["uniform"],"uniform");size(page,"uniform");page.screenshot(path=out/"workflow-uniform.png");r,ef=verify_artifacts(page,"uniform");t=r["downstream_result"]["totals"];close(t["allocated_total"],45);close(t["residual_total"],105)
        assert standalone.read_bytes()==(out/"uniform-support.geojson").read_bytes()
        assert json.loads(standalone_e.read_text(encoding="utf-8"))["sha256"]==r["grid_binding"]["reconstruction_sha256"]
        l("#flowGridView").click();assert l("#gridMap").is_visible() and l("#flowMap").is_hidden();l("#flowAllocationView").click();assert l("#flowMap").is_visible()
        l("#flowReopenPanel summary").click();l("#flowSaved").set_input_files(ef);page.get_by_text(ef.name,exact=True).wait_for()
        assert l("#flowEvidence").is_disabled();l("#flowVerify").click();page.get_by_text("Saved workflow recomputed and matched.").wait_for()
        assert download(page,"flowEvidence","uniform-reopened.json").read_bytes()==ef.read_bytes()
        l("#flowUnit").fill("changed");assert l("#flowEvidence").is_disabled();l("#flowConfirm").check();l("#flowVerify").click();page.get_by_text("Blocked:",exact=False).wait_for()
        l("#flowRestore").click();assert l("#flowUnit").input_value()=="people" and not l("#flowConfirm").is_checked();l("#flowConfirm").check();l("#flowVerify").click();page.get_by_text("Saved workflow recomputed and matched.").wait_for()
        l("#flowBack").click();l("#size").fill("101");assert l("#flowSetup").is_hidden() and l("#flowEvidence").is_disabled() and l("#results").is_hidden()
        results["uniform"]={"source_total":t["source_total"],"allocated":t["allocated_total"],"residual":t["residual_total"],"binding":r["grid_binding"],"raw_export_hashes_verified":True,"standalone_support_byte_equal":True,"reopen_byte_equal":True,"changed_allocation_and_grid_locked":True,"support_reupload_count":0,"page_navigation_count":0}
        ctx.close()
        ctx,page=start();l=page.locator;grid(page,weighted,files["auxiliary"][0]);direct(page,files["auxiliary"],"auxiliary");size(page,"auxiliary");page.evaluate("window.scrollTo(0,0);document.querySelector('aside').scrollTop=0");page.screenshot(path=out/"workflow-auxiliary.png");r,ef=verify_artifacts(page,"auxiliary");t=r["downstream_result"]["totals"];close(t["uniform_allocated"],50);close(t["ancillary_allocated"],100);close(t["ancillary_residual"],0)
        assert r["ancillary_raw_sha256"]==digest(files["auxiliary"][2])
        l("#flowCoverage").select_option("complete_classification");assert l("#flowEvidence").is_disabled();l("#flowConfirm").check();l("#flowRun").click();page.get_by_text("Incomplete ancillary classification",exact=False).wait_for();assert l("#flowOutcome").is_hidden()
        results["auxiliary"]={"source_total":t["source_total"],"uniform":t["uniform_allocated"],"weighted":t["ancillary_allocated"],"residual":t["ancillary_residual"],"raw_export_hashes_verified":True,"incomplete_auxiliary_blocked":True}
        ctx.close()
        ctx,page=start(390,"zh-CN");grid(page,uniform,files["uniform"][0]);direct(page,files["uniform"],"uniform");size(page,"mobile-zh");page.screenshot(path=out/"workflow-mobile-zh.png",full_page=True);ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    report={**results,"viewport":sizes,"external_requests":external,"browser_errors":errors,"scope":"Synthetic known lattice and target/mask; numerical and workflow validation, not human productivity or empirical accuracy."}
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
