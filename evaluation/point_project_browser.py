"""Point project save/verified reopen through the actual local browser UI."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inspector_bridge import Bridge,Session,Workspace


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("samples",type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start();browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"]);ctx=browser.new_context(viewport={"width":1500,"height":1000},accept_downloads=True);external=[];errors=[]
        def route(r):
            if r.request.url.startswith(server.origin+"/"):r.continue_()
            else:external.append(r.request.url);r.abort()
        ctx.route("**/*",route);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept());l=page.locator
        def download(button,name):
            with page.expect_download() as dl:l("#"+button).click()
            dest=a.out/name;dl.value.save_as(dest);return dest
        def open_project(path):
            if not l("#projectTools").evaluate("e=>e.open"):l("#projectTools summary").click()
            l("#projectFile").set_input_files(path);l("#cancelProject").wait_for(state="visible")
        def project_state():return page.evaluate("({sha:result.sha256,notes,selected,selectedFace,filter:document.querySelector('#filter').value})")
        def current():l("#results").wait_for(state="visible");assert l("#projectSave").is_enabled()
        def historical():assert not l("#results").is_visible() and l("#projectSave").is_disabled() and l("#csvExport").is_disabled() and l("#jsonExport").is_disabled()
        def inputs(points,polygons):l("#points").set_input_files(points);l("#polygons").set_input_files(polygons)
        try:
            page.goto(server.origin+"/point-review");l("#demo").click();current()
            l("#detail textarea").fill("Synthetic review note");l("#faces button").first.click();state=project_state();syn_csv=download("csvExport","synthetic.csv").read_bytes();syn=download("projectSave","synthetic.project.json");doc=json.loads(syn.read_text(encoding="utf8"));assert doc["source_mode"]=="synthetic" and doc["audit_sha256"]==state["sha"] and not any(k in doc for k in ("result","point_collection","polygon_collection","source_inputs"))
            page.reload();open_project(syn);assert l("#verifyProject").is_enabled();l("#verifyProject").click();current();assert project_state()==state and download("csvExport","synthetic-reopened.csv").read_bytes()==syn_csv
            points=a.samples/"osm-tagged-points.geojson";polygons=a.samples/"nyc-primary.geojson";inputs(points,polygons);l("#pointCrs").fill("");l("#polygonCrs").fill("");l("#radius").fill("0");l("#semantics").select_option("representative");l("#analyze").click();current();l("#filter").select_option("good");l("#caseList button").first.click();l("#detail textarea").fill("Public NYC review: representative marker, not verified identity.");l("#detail [data-candidate-face]").first.click();expected=project_state();csv0=download("csvExport","nyc.csv").read_bytes();project=download("projectSave","nyc.project.json");doc=json.loads(project.read_text(encoding="utf8"));assert doc["source_mode"]=="imported" and doc["audit_sha256"]==expected["sha"] and doc["review_notes"]==expected["notes"];assert not any(k in doc for k in ("result","point_collection","polygon_collection","source_inputs"))
            page.reload();open_project(project);assert l("#verifyProject").is_disabled();inputs(polygons,polygons);l("#verifyProject").click();l("#status.error").wait_for();historical();assert l("#cancelProject").is_visible()
            inputs(points,polygons);l("#verifyProject").click();current();assert project_state()==expected;assert download("csvExport","nyc-reopened.csv").read_bytes()==csv0
            l("#lang").select_option("zh-CN");page.screenshot(path=a.out/"point-project-verified-zh.png");l("#lang").select_option("en")
            # Tampering with the note must not replace the previously verified audit.
            l("#detail textarea").fill("Unsaved old review retained");old=project_state();tampered=json.loads(project.read_text(encoding="utf8"));tampered["review_notes"][expected["selected"]]="tampered note";bad=a.out/"tampered.project.json";bad.write_text(json.dumps(tampered),encoding="utf8");open_project(bad);inputs(points,polygons);l("#verifyProject").click();l("#status.error").wait_for();historical();assert project_state()==old;l("#cancelProject").click();historical();l("#analyze").click();current();assert project_state()==old
            l("#lang").select_option("zh-CN");page.screenshot(path=a.out/"point-project-reopened-zh.png");assert not external and not errors,(external,errors)
            report={"synthetic_reopen_exact":True,"real_reopen_exact":True,"wrong_data_blocked":True,"tampered_note_blocked":True,"historical_lock_retained":True,"unsaved_previous_notes_preserved":True,"source_and_face_filter_restored":True,"csv_byte_identical":True,"real_sha256":expected["sha"],"external_requests":0,"browser_errors":errors};(a.out/"point-project-report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
        finally:browser.close();server.shutdown()

if __name__=="__main__":main()