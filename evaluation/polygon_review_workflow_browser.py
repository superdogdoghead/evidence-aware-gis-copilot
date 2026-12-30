"""Actual NYC polygon workflow; P4 vs P5, offline Chromium, source and export binding."""
import argparse
from contextlib import closing
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
from zipfile import ZipFile
from playwright.sync_api import sync_playwright
from guided_point_browser import serve

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("nyc", type=Path)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--chromium", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    files = [args.nyc / "nyc-primary.geojson", args.nyc / "osm-buildings.geojson"]
    errors, external = [], []
    def sha(raw):
        return hashlib.sha256(raw).hexdigest()
    def attach(page, i, path):
        loc = page.locator
        loc("#uploads input[type=file]").nth(i).set_input_files(path)
        loc("body:not([inert])").wait_for()
        loc("#uploads").get_by_role("button", name="Open layer").click()
        loc("body:not([inert])").wait_for()
    def click(page, id):
        page.locator("#" + id).click()
        page.locator("body:not([inert])").wait_for()
    def get_download(page, selector, filename):
        with page.expect_download() as h:
            selector.click()
        dest = out / filename
        h.value.save_as(dest)
        return dest
    def new_page(browser, url):
        ctx = browser.new_context(viewport={"width":1280, "height":720}, accept_downloads=True)
        def route(r):
            if r.request.url.startswith(url+"/"): r.continue_()
            else: external.append(r.request.url);r.abort()
        ctx.route("**/*",route)
        page = ctx.new_page()
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(url+"/generic")
        page.locator("body:not([inert])").wait_for()
        page.set_default_timeout(12000)
        return ctx,page
    with serve(args.baseline.resolve(),out) as base, serve(ROOT,out) as new, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.chromium),headless=True,
                                     args=["--disable-background-networking","--no-proxy-server"])
        before={}
        context,page=new_page(browser,base)
        l=page.locator
        click(page,"demo");click(page,"import")
        for i,path in enumerate(files):attach(page,i,path)
        click(page,"checkSpatial")
        before["objective"]=l("#objective").input_value()
        assert before["objective"]=="Synthetic forest canopy height"
        l("#thresholdOpen").click();click(page,"thresholdRun")
        l("#thresholdResults select").select_option("1")
        before["legend"]=l("#thresholdLegend").inner_text()
        assert "Removedlinks41" in "".join(before["legend"].split()),before["legend"]
        page.screenshot(path=out/"p4-threshold-before.png")
        context.close()
        # A fresh comparison is the independent unchanged numerical reference.
        oldctx,oldpage=new_page(browser,base)
        for i,path in enumerate(files):attach(oldpage,i,path)
        click(oldpage,"checkSpatial")
        old_sha=oldpage.evaluate("view.project.snapshot.sha256")
        old_pairs=oldpage.evaluate("view.project.snapshot.result.intersections")
        oldctx.close()

        context,page=new_page(browser,new)
        l=page.locator
        click(page,"demo");click(page,"import")
        attach(page,0,files[0])
        assert l("#list").is_hidden()
        assert l("#side").get_by_text("Previous snapshot evidence",exact=True).is_visible()
        assert l("#side").get_by_text("Previous snapshot only.",exact=False).is_visible()
        click(page,"checkSpatial")
        assert "Replace the remaining synthetic layer" in l("#message").inner_text()
        attach(page,1,files[1])
        click(page,"checkSpatial")
        assert l("#objective").input_value()=="Geometry-first spatial correspondence check"
        assert old_sha==page.evaluate("view.project.snapshot.sha256")
        assert old_pairs==page.evaluate("view.project.snapshot.result.intersections")
        assert page.evaluate("view.project.snapshot.result.summary.spatial_summary.layers.primary.imported")==39
        assert page.evaluate("view.project.snapshot.result.summary.spatial_summary.layers.comparison.imported")==58
        assert page.evaluate("view.project.snapshot.result.summary.spatial_summary.cases.total")==57
        click(page,"guideSpatial")
        assert l("#queueOrder").input_value()=="cues"
        assert "50 unresolved" in l("#queueProgress").inner_text()
        selected=page.evaluate("view.project.selected")
        case=page.evaluate("view.project.snapshot.result.cases.find(c=>c.id===view.project.selected)")
        assert case["relation"]=="one_to_many"
        l("#side").get_by_text("Overlap & members",exact=True).click()
        assert l(".review-pair-table").is_visible()
        assert "Accepted" in l(".review-pair-table").inner_text()
        assert "Below threshold" in l(".review-pair-table").inner_text()
        assert l("#side").get_by_text("Exact intersection JSON",exact=True).is_visible()
        assert not l("#side details").filter(has_text="Exact intersection JSON").last.evaluate("e=>e.open")
        l("#queueProgress").scroll_into_view_if_needed();page.screenshot(path=out/"p5-review-queue-en.png")
        l("#side select").select_option("Review completed")
        l("#side textarea").fill("Confirmed review workflow state, not entity identity.")
        assert "49 unresolved" in l("#queueProgress").inner_text()
        click(page,"nextUnresolved")
        assert page.evaluate("view.project.selected")!=selected
        click(page,"prevUnresolved")
        assert page.evaluate("view.project.selected")!=selected # resolved record excluded
        assert page.evaluate("view.project.reviews")[selected]["state"]=="Review completed"
        click(page,"thresholdOpen");click(page,"thresholdRun")
        assert l("#thresholdResults select").input_value()=="1"
        assert "Featureswithremovedlinks41" in "".join(l("#thresholdLegend").inner_text().split()),l("#thresholdLegend").inner_text()
        assert l("#thresholdResults .threshold-compare-card b").all_inner_texts()==["40","40","19"]
        assert "+0 / −21 links" in l("#thresholdResults").inner_text()
        assert page.evaluate("view.project.snapshot.sha256")==old_sha
        assert l("#side").is_hidden()
        assert l("main > aside").first.is_hidden()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=out/"p5-threshold-en.png")
        l("#language").select_option("zh-CN")
        assert "移除候选关系的要素41" in "".join(l("#thresholdLegend").inner_text().split())
        assert "候选敏感性" in l("#thresholdResults").inner_text()
        page.screenshot(path=out/"p5-threshold-zh.png")
        page.set_viewport_size({"width":390,"height":844})
        l("#thresholdResults").scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=out/"p5-threshold-mobile-zh.png")
        page.set_viewport_size({"width":1280,"height":720})
        l("#language").select_option("en")
        report_path=get_download(page,l("#thresholdResults").get_by_role("button",name="Evidence JSON"),"p5-sensitivity.json")
        report=json.loads(report_path.read_text(encoding="utf-8"))
        assert report["alternatives"][1]["edge_counts"]["removed"]==21
        assert report["alternatives"][1]["feature_counts"]["removed"]==41
        click(page,"thresholdOpen")
        assert l("#thresholdDetails").is_visible()
        l("#thresholdReopen").set_input_files(report_path);l("body:not([inert])").wait_for()
        reopened_report=get_download(page,l("#thresholdResults").get_by_role("button",name="Evidence JSON"),"p5-sensitivity-reopen.json")
        assert report_path.read_bytes()==reopened_report.read_bytes()
        click(page,"thresholdOpen")
        l("#thresholdSchemes input").first.fill(".72")
        assert l("#thresholdResults").is_hidden()
        click(page,"thresholdRun")
        assert l("#thresholdResults").is_visible()
        # GIS export stays under explicit full-project + selected GIS scope.
        click(page,"deliver")
        assert l("#thresholdResults").is_hidden()
        assert "GIS scope: 57 cases" in l("#bundleScope").inner_text() # GIS scope defaults to all
        l("#exportScope").select_option("filtered")
        assert "GIS scope: 50 cases" in l("#bundleScope").inner_text()
        l("#exportBundle").scroll_into_view_if_needed();page.screenshot(path=out/"p5-delivery-en.png")
        zip1=get_download(page,l("#exportBundle"),"polygon-review.zip")
        zip2=get_download(page,l("#exportBundle"),"polygon-review-repeat.zip")
        assert zip1.read_bytes()==zip2.read_bytes()
        with ZipFile(zip1) as z:
            m=json.loads(z.read("manifest.json"))
            assert m["snapshot_sha256"]==old_sha and m["project_scope"]=="all_cases"
            assert m["gis_export_scope"]=="filtered" and m["gis_counts"]["cases"]==50
            assert len(z.namelist())==8 and not m["original_source_file_bytes_included"]
            for name,v in m["files"].items():assert sha(z.read(name))==v["sha256"]
            pr=json.loads(z.read("project.json"))
            assert len(pr["snapshot"]["result"]["cases"])==57
            assert pr["reviews"][selected]["state"]=="Review completed"
            path=out/"package-project.json";path.write_bytes(z.read("project.json"))
            gp=out/"package-review.gpkg";gp.write_bytes(z.read("gis/review-layers.gpkg"))
            features=list(csv.DictReader(io.StringIO(z.read("gis/review-features.csv").decode())))
            pairs=list(csv.DictReader(io.StringIO(z.read("gis/candidate-pairs.csv").decode())))
            assert len(features)==m["gis_counts"]["primary_features"]+m["gis_counts"]["comparison_features"]
            assert len(pairs)==m["gis_counts"]["intersecting_pairs"]
            assert set(r["case_id"] for r in features)<=set(c["id"] for c in pr["snapshot"]["result"]["cases"])
            with closing(sqlite3.connect(gp)) as db:
                assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
                assert db.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0]==len(pairs)
        page.reload();l("body:not([inert])").wait_for()
        l("#project").set_input_files(path);l("body:not([inert])").wait_for()
        assert "sources unavailable" in l("#side").inner_text()
        click(page,"import")
        for i,f in enumerate(files):attach(page,i,f)
        click(page,"rebind")
        assert page.evaluate("view.project.snapshot.sha256")==old_sha
        assert page.evaluate("view.project.reviews")[selected]["state"]=="Review completed"
        context.close()

        # Deliberately authored objective survives the synthetic-to-real transition.
        context,page=new_page(browser,new)
        l=page.locator
        click(page,"demo")
        if not l("#objective").is_visible(): click(page,"focusMap")
        l("#objective").fill("User-owned cross-layer research question")
        click(page,"import")
        for i,f in enumerate(files):attach(page,i,f)
        click(page,"checkSpatial")
        assert l("#objective").input_value()=="User-owned cross-layer research question"
        context.close()
        browser.close()
    assert not errors and not external,(errors,external)
    result=dict(before=before,source_counts=[39,58],snapshot_sha256=old_sha,candidate_links=[40,40,19],
                removed_links=21,features_with_removed_links=41,selected_case=selected,
                unchanged_intersections=len(old_pairs),bundle_sha256=sha(zip1.read_bytes()),
                bundle_bytes=zip1.stat().st_size,scope=m["gis_counts"],errors=errors,external_requests=external)
    (out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
