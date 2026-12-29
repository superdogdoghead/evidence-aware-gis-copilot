"""Public points and buildings: actual homepage guided entry, independent geometry, export/reopen."""
import argparse,json,hashlib,sqlite3
from pathlib import Path
from shapely.geometry import shape
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def main():
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("samples",type=Path);a.add_argument("chrome",type=Path);p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
    samples=p.samples.resolve();points=samples/"osm-tagged-points.geojson";polygons=samples/"nyc-primary.geojson"
    pp=json.loads(points.read_text(encoding="utf-8"));pg=json.loads(polygons.read_text(encoding="utf-8"))
    shapes=[shape(x["geometry"]) for x in pg["features"]]
    interior=[sum(g.contains(shape(f["geometry"])) for g in shapes) for f in pp["features"]]
    expected={"interior_unique":sum(n==1 for n in interior),"no_candidate":sum(n==0 for n in interior)}
    assert expected=={"interior_unique":47,"no_candidate":55}
    errors=[];ext=[];sizes={};root=Path(__file__).resolve().parents[1]
    with serve(root,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
        for w in (1600,390):
            ctx=browser.new_context(viewport={"width":w,"height":1000 if w>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else(ext.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/home");page.locator('a.guided-card[data-task="guided-point"]').click();page.wait_for_load_state("networkidle");l=page.locator
            l("#lang").select_option("zh-CN");l("#guidedFiles").set_input_files([points,polygons]);l("#guidedCards").wait_for(state="visible");assert l("#analyze").is_disabled()
            l("#semantics").select_option("representative");l("#analyze").click();l("#results").wait_for(state="visible")
            l("#detail textarea").fill("Independent review; relation only.")
            def download(id,name):
                with page.expect_download() as h:l("#"+id).click()
                path=out/name;h.value.save_as(path);return path
            evidence=download("jsonExport",f"point-{w}.json");r=json.loads(evidence.read_text(encoding="utf8"))["result"]
            assert all(r["counts"][k]==v for k,v in expected.items())
            sizes[w]=page.evaluate("()=>[innerWidth,document.documentElement.scrollWidth]");assert sizes[w][1]<=sizes[w][0]+1,sizes[w]
            page.screenshot(path=out/f"point-{w}.png");csv=download("csvExport",f"point-{w}.csv");gpkg=download("gpkgExport",f"point-{w}.gpkg")
            with sqlite3.connect(gpkg) as c:assert c.execute("PRAGMA integrity_check").fetchone()==("ok",)
            project=download("projectSave",f"point-{w}.project.json")
            if w==1600:
                page.reload();l("#projectTools summary").click();l("#projectFile").set_input_files(project);l("#cancelProject").wait_for(state="visible");l("#points").set_input_files(points);l("#polygons").set_input_files(polygons);l("#verifyProject").click();l("#results").wait_for(state="visible");assert download("jsonExport","point-reopened.json").read_bytes()==evidence.read_bytes()
            ctx.close()
        browser.close()
    assert not errors and not ext,(errors,ext)
    print(json.dumps({"point_sha":hashlib.sha256(points.read_bytes()).hexdigest(),"polygon_sha":hashlib.sha256(polygons.read_bytes()).hexdigest(),"counts":r["counts"],"sizes":sizes,"errors":errors,"external":ext,"reopen_byte_equal":True,"gpkg_ok":True}))
if __name__=="__main__":main()
