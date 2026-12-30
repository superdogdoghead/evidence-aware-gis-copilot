"""End-to-end independent browser acceptance with existing public cut CSVs."""
import argparse, hashlib, json, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from guided_point_browser import serve

def sha(b): return hashlib.sha256(b).hexdigest()

def main():
    a=argparse.ArgumentParser()
    for arg in ("out","fine","coarse","weight","chrome"): a.add_argument(arg,type=Path)
    p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
    with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
        errors=[]; extern=[]
        def context():
            ctx=browser.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
            ctx.route("**/*",lambda route:route.continue_() if route.request.url.startswith(url+"/") else (extern.append(route.request.url),route.abort()))
            pg=ctx.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.goto(url+"/home")
            pg.locator('[data-task="guided-cross-scale"]').click();pg.locator("#lang").select_option("en")
            return ctx,pg
        ctx,page=context();l=page.locator
        assert l("#researchWorkflow").is_visible() and l("#rwState1").get_attribute("data-state")=="pending"
        l("#source").set_input_files(p.fine.resolve());l("#csvSetup").wait_for(state="visible");l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]")
        l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#crossScalePanel").wait_for(state="visible")
        assert l("#rwState1").get_attribute("data-state")=="done"
        print("PASS fine grid / research stages",flush=True)
        l("#csCoarseFile").set_input_files(p.coarse.resolve());page.get_by_text(p.coarse.name,exact=True).first.wait_for();l("#csPreset").click()
        l("#csIndicator").fill("Vor1919");l("#csUnit").fill("buildings");l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis")
        l("#csWeightFile").set_input_files(p.weight.resolve());page.get_by_text(p.weight.name,exact=True).first.wait_for();l("#csWeightUnit").fill("residential area density");l("#csWeightReference").fill("OSM mapped residential footprint")
        l("#csWeightConfirm").check();l("#csConfirm").check();assert l("#rwState2").get_attribute("data-state")=="ready";l("#csRun").click()
        expect(l("#csBundle")).to_be_enabled(timeout=60000)
        assert l("#rwState3").get_attribute("data-state")=="done" and l("#rwState4").get_attribute("data-state")=="ready"
        print("PASS connected method comparison",flush=True)
        def download(button,file,pg=page):
            with pg.expect_download() as h:pg.locator(button).click()
            h.value.save_as(file);return file.read_bytes()
        package=out/"research-bundle.zip";data=download("#csBundle",package)
        evidence=download("#csJSON",out/"evidence.json");r=json.loads(evidence)
        assert r["totals"]["published"]==141 and r["totals"]["unpublished"]==159 and r["totals"]["fine_published_total"]==330 and r["totals"]["official_coarse_total"]==376
        with zipfile.ZipFile(package) as z:
            assert z.testzip() is None
            m=json.loads(z.read("manifest.json"));assert m["result_sha256"]==r["sha256"] and not m["raw_inputs_included"]
            assert m["inputs"]["fine"]["original_archive_or_csv_sha256"]==sha(p.fine.read_bytes())
            assert m["inputs"]["coarse"]["original_archive_or_csv_sha256"]==sha(p.coarse.read_bytes())
            assert m["inputs"]["weight"]["original_geotiff_sha256"]==sha(p.weight.read_bytes())
            assert set(z.namelist())==set(m["artifacts"])|{"manifest.json"} and len(z.namelist())==10
            for name,info in m["artifacts"].items():
                b=z.read(name);assert len(b)==info["bytes"] and sha(b)==info["sha256"]
            assert z.read("evidence/reconciliation.json")==evidence
            assert m["metrics"]==r["paired_import"]["full_metrics"]
            (out/"project.json").write_bytes(z.read("project.json"))
            for k,name in {"allocation_json":"evidence/allocation.json","paired_json":"evidence/paired-validation.json","source_geojson":"derived/source-support.geojson","target_geojson":"derived/targets.geojson","observation_csv":"derived/published-observations.csv"}.items():
                assert sha(z.read(name))==r["controlled_benchmark"]["artifact_sha256"][k]
        l("#researchWorkflow").scroll_into_view_if_needed();page.screenshot(path=out/"research-home-desktop.png")
        l("#csBundle").scroll_into_view_if_needed();page.screenshot(path=out/"research-delivery-desktop.png")
        page.set_viewport_size({"width":390,"height":844});l("#lang").select_option("zh-CN");l("#researchWorkflow").scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1");page.screenshot(path=out/"research-home-mobile.png")
        l("#csWeightReference").fill("changed source declaration");assert l("#csBundle").is_disabled() and l("#csJSON").is_disabled()
        ctx.close()
        ctx,pg=context();l=pg.locator;l("#projectPanel summary").click()
        bad=out/"tampered.json";m=json.loads((out/"project.json").read_text(encoding="utf-8"));m["evidence"]+=" ";bad.write_text(json.dumps(m),encoding="utf-8")
        l("#projectFile").set_input_files(bad);pg.get_by_text("seal mismatch",exact=False).wait_for();assert l("#projectApply").is_disabled()
        l("#projectFile").set_input_files(out/"project.json");expect(l("#projectApply")).to_be_enabled();l("#projectApply").click()
        l("#projectBindfine").set_input_files({"name":"wrong.csv","mimeType":"text/csv","buffer":b"id,x,y\n1,0,0\n"});pg.get_by_text("fingerprint mismatch",exact=False).wait_for();assert l("#run").is_disabled()
        for k,path in [("fine",p.fine),("coarse",p.coarse),("weight",p.weight)]:
            l("#projectBind"+k).set_input_files(path.resolve());expect(l("#projectState"+k)).to_contain_text("Exact source bytes bound",timeout=60000)
        l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#crossScalePanel").wait_for(state="visible");assert l("#csRun").is_disabled()
        l("#csWeightConfirm").check();l("#csConfirm").check();l("#csVerify").click()
        expect(l("#csBundle")).to_be_enabled(timeout=60000)
        assert download("#csJSON",out/"restored-evidence.json",pg)==evidence
        assert download("#csBundle",out/"restored-bundle.zip",pg)==data
        print("PASS same original bindings; evidence and archive byte-identical; wrong source and tamper rejected",flush=True)
        ctx.close();browser.close()
    assert not errors and not extern,(errors,extern)
    print(json.dumps({"archive_bytes":len(data),"members":10,"original_inputs":3,"previous_individual_downloads":8,"combined_downloads":1,"totals":r["totals"],"metrics":r["paired_import"]["full_metrics"],"external_requests":extern,"page_errors":errors},indent=2))
if __name__=="__main__":main()
