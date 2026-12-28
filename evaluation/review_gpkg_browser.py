"""Actual browser GeoPackage download acceptance for point and area modes."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inspector_bridge import Bridge,Session,Workspace


def inspect_gpkg(path,mode,expected,sha,note=None):
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert db.execute("PRAGMA application_id").fetchone()[0]==0x47504b47
        tables={x[0] for x in db.execute("SELECT table_name FROM gpkg_contents")}
        p,q,edges,pk,qk=("point_review","polygon_review","candidate_edges","point_key","polygon_key") if mode=="point" else ("source_allocation","target_allocation","allocation_edges","source_key","target_key")
        assert {p,q,edges,"export_summary","warnings"}<=tables,tables
        assert db.execute(f"SELECT count(*) FROM {p}").fetchone()[0]==expected[0]
        assert db.execute(f"SELECT count(*) FROM {q}").fetchone()[0]==expected[1]
        assert db.execute(f"SELECT count(*) FROM {edges}").fetchone()[0]==expected[2]
        assert db.execute(f"SELECT count(*) FROM {edges} e LEFT JOIN {p} p ON e.{pk}=p.{pk} LEFT JOIN {q} q ON e.{qk}=q.{qk} WHERE p.{pk} IS NULL OR q.{qk} IS NULL").fetchone()[0]==0
        assert db.execute("SELECT DISTINCT audit_sha256 FROM export_summary").fetchall()==[(sha,)]
        assert set(db.execute("SELECT table_name FROM gpkg_geometry_columns").fetchall())>={(p,),(q,)}
        if note:assert db.execute(f"SELECT count(*) FROM {p} WHERE review_note=?",(note,)).fetchone()[0]==1
        return {"counts":expected,"audit_sha256":sha,"tables":sorted(tables),"edge_closure":True,"note_retained":bool(note)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("point",type=Path);p.add_argument("area",type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start();browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"]);ctx=browser.new_context(viewport={"width":1500,"height":1000},accept_downloads=True);external=[];errors=[];report={}
        def route(r):
            if r.request.url.startswith(server.origin+"/"):r.continue_()
            else:external.append(r.request.url);r.abort()
        ctx.route("**/*",route);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept());l=page.locator
        def download(button,name):
            with page.expect_download() as save:l("#"+button).click()
            dest=a.out/name;save.value.save_as(dest);return dest
        def current():l("#results").wait_for(state="visible");assert l("#gpkgExport").is_enabled()
        def stale():assert not l("#results").is_visible() and l("#gpkgExport").is_disabled();page.evaluate("document.querySelector('#gpkgExport').onclick()")
        def gpkg(mode,name,expected,note=None):
            sha=page.evaluate("result.sha256");file=download("gpkgExport",name+".gpkg");current();return inspect_gpkg(file,mode,expected,sha,note)
        def point_sources(left,right):l("#points").set_input_files(left);l("#polygons").set_input_files(right)
        def area_sources(left,right):
            l("#source").set_input_files(left);l("#target").wait_for(state="visible");page.wait_for_function("() => !document.getElementById('target').disabled")
            l("#target").set_input_files(right);page.wait_for_function("() => !document.getElementById('source').disabled")
        def point_project(path):
            if not l("#projectTools").evaluate("e=>e.open"):l("#projectTools summary").click()
            l("#projectFile").set_input_files(path);l("#cancelProject").wait_for(state="visible")
        def area_project(path):
            if not l("#projectPanel").evaluate("e=>e.open"):l("#projectPanel summary").click()
            l("#project").set_input_files(path);l("#projectActions").wait_for(state="visible")
        try:
            page.goto(server.origin+"/point-review");l("#demo").click();current();l("#filter").select_option("good");report["point_synthetic"]=gpkg("point","point-synthetic",(6,2,6))
            points=a.point/"osm-tagged-points.geojson";polygons=a.point/"nyc-primary.geojson";point_sources(points,polygons);l("#pointCrs").fill("");l("#polygonCrs").fill("");l("#radius").fill("0");l("#semantics").select_option("representative");l("#analyze").click();current();l("#filter").select_option("good");l("#caseList button").first.click();note="Public point GIS review note";l("#detail textarea").fill(note);report["point_real"]=gpkg("point","point-real",(102,39,47),note)
            # Genuine backend rejection of inconsistent audit/payload; no download and no note lost.
            page.evaluate("boundPayload.radius_m=1");events=[];page.on("download",lambda d:events.append(d.suggested_filename));l("#gpkgExport").click();l("#status.error").wait_for();current();assert not events and l("#detail textarea").input_value()==note;page.evaluate("boundPayload.radius_m=0")
            project=download("projectSave","point-project.json");l("#radius").fill("1");stale();l("#radius").fill("0");stale();page.reload();point_project(project);stale();point_sources(points,polygons);l("#verifyProject").click();current();report["point_reopened"]=gpkg("point","point-reopened",(102,39,47),note);l("#lang").select_option("zh-CN");l("#gpkgExport").scroll_into_view_if_needed();page.screenshot(path=a.out/"point-gis-delivery-zh.png")
            tampered=json.loads(project.read_text(encoding="utf8"));tampered["audit_sha256"]="0"*64;bad=a.out/"point-tampered.json";bad.write_text(json.dumps(tampered),encoding="utf8");point_project(bad);stale();point_sources(points,polygons);l("#verifyProject").click();l("#status.error").wait_for();stale()
            page.goto(server.origin+"/area-allocation");l("#lang").select_option("en");l("#demo").click();current();report["area_synthetic"]=gpkg("area","area-synthetic",(3,2,3))
            source=a.area/"census-tracts.geojson";target=a.area/"voting-districts.geojson";area_sources(source,target);l("#sourceCrs").fill("");l("#targetCrs").fill("");l("#field").select_option("POP100");l("#confirm").check();l("#analyze").click();current();l("#filter").select_option("residual");l("#caseList button").first.click();note="Public area allocation review note";l("#detail textarea").fill(note);report["area_real"]=gpkg("area","area-real",(2,4,7),note)
            page.evaluate("activePayload.field='invalid_fake_field'");event_count=len(events);l("#gpkgExport").click();l("#status.error").wait_for();current();assert len(events)==event_count and l("#detail textarea").input_value()==note;page.evaluate("activePayload.field='POP100'")
            project=download("saveProject","area-project.json");l("#sourceCrs").fill("EPSG:4326");stale();l("#sourceCrs").fill("");stale();page.reload();area_project(project);stale();area_sources(source,target);l("#confirm").check();l("#verifyProject").click();current();report["area_reopened"]=gpkg("area","area-reopened",(2,4,7),note);l("#lang").select_option("zh-CN");l("#gpkgExport").scroll_into_view_if_needed();page.screenshot(path=a.out/"area-gis-delivery-zh.png")
            bad=a.out/"area-tampered.json";tampered=json.loads(project.read_text(encoding="utf8"));tampered["audit_sha256"]="0"*64;bad.write_text(json.dumps(tampered),encoding="utf8");area_project(bad);stale();area_sources(source,target);l("#confirm").check();l("#verifyProject").click();l("#projectStatus.error").wait_for();stale()
            assert not external and not errors,(external,errors);report.update({"stale_and_tampered_locked":True,"mismatched_payload_blocked_no_download":True,"notes_after_failed_export":True,"filter_does_not_subset":True,"external_requests":0,"browser_errors":errors});(a.out/"gpkg-browser-report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
        finally:browser.close();server.shutdown()

if __name__=="__main__":main()