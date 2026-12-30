"""Browser acceptance for public P0 outputs and synthetic reference edge cases."""
import argparse, csv, hashlib, json, math, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    a=argparse.ArgumentParser()
    for arg in ("out","bundle","chrome"):a.add_argument(arg,type=Path)
    p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
    model=out/"public-scenarios.csv";ref=out/"public-reference.csv"
    with zipfile.ZipFile(p.bundle) as z:
        pair=json.loads(z.read("evidence/paired-validation.json"))
        ref.write_bytes(z.read("derived/published-observations.csv"))
    assert pair["config"]["relationship"]=="same_source" and len(pair["rows"])==141
    # A deliberately predeclared 50/50 arithmetic mixture, not a fitted model or independent prediction.
    observed={r["stable_id"]:r["observed"] for r in pair["rows"]}
    est={}
    with model.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f);writer.writerow(["id","Uniform","Raster-weighted","50-50 mixture"])
        for r in pair["rows"]:
            u=r["models"]["uniform"]["estimate"];w=r["models"]["auxiliary"]["estimate"]
            values=[u,w,(u+w)/2];est[r["stable_id"]]=values
            writer.writerow([r["stable_id"],*values])
    expected=[]
    for j in range(3):
        errors=[est[k][j]-v for k,v in observed.items()]
        rel=[abs(est[k][j]-v)/v for k,v in observed.items() if v>0]
        expected.append({"mae":sum(map(abs,errors))/len(errors),"rmse":math.sqrt(sum(e*e for e in errors)/len(errors)),"mean_absolute_relative_error":sum(rel)/len(rel)})
    errors=[];external=[]
    with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
        def context():
            ctx=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True)
            ctx.route("**/*",lambda route:route.continue_() if route.request.url.startswith(url+"/") else (external.append(route.request.url),route.abort()))
            pg=ctx.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.goto(url+"/home")
            pg.locator('[data-task="guided-scenario"]').click();pg.locator("#lang").select_option("en")
            return ctx,pg
        def file(pg,scenario,reference=None):
            l=pg.locator;l("#scenarioFile").set_input_files(scenario);expect(l("#fileStatus")).to_contain_text("Loaded")
            if reference:
                l("#refPanel summary").click();l("#refFile").set_input_files(reference);expect(l("#refStatus")).to_contain_text("Loaded")
        def declarations(pg,columns,relationship):
            l=pg.locator
            for c in columns:l("#variants").get_by_text(c,exact=True).click()
            l("#baseline").select_option(columns[0])
            for k,v in {"quantity":"Vor1919 count","unit":"buildings","period":"2022-05-15","support":"Declared published 100m support; no unknown cells","source":"Public P0 paired evidence "+pair["sha256"]+"; third is prespecified 50/50 mixture, not an independent model"}.items():l("#"+k).fill(v)
            l("#semantics").select_option("additive_total")
            if relationship:
                l("#copyRef").click();l("#refSource").fill("Published fine rows, same-source held-in comparison from P0; sample not independent")
                l("#relationship").select_option(relationship);l("#refConfirm").check()
            l("#confirm").check()
        def download(pg,id,path):
            with pg.expect_download() as h:pg.locator(id).click()
            h.value.save_as(path);return path.read_bytes()
        ctx,page=context();l=page.locator;file(page,model,ref);declarations(page,["Uniform","Raster-weighted","50-50 mixture"],"same_source")
        l("#run").click();expect(l("#results")).to_be_visible(timeout=60000)
        evidence=download(page,"#evidence",out/"evidence.json");r=json.loads(evidence)
        assert r["inputs"]=={"scenario_csv_sha256":sha(model),"reference_csv_sha256":sha(ref)}
        assert r["sample"]["roster_n"]==r["sample"]["common_n"]==r["sample"]["reference_scored_n"]==141
        assert r["models"][0]["reference_metrics"]["relative_count"]==48
        for j,m in enumerate(r["models"]):
            for k,v in expected[j].items():assert math.isclose(m["reference_metrics"][k],v,abs_tol=1e-10)
            assert math.isclose(m["common_total"],330,abs_tol=1e-10)
        assert math.isclose(r["models"][0]["reference_metrics"]["mae"],pair["metrics"]["uniform"]["mae"],abs_tol=1e-10)
        assert math.isclose(r["models"][1]["reference_metrics"]["mae"],pair["metrics"]["auxiliary"]["mae"],abs_tol=1e-10)
        rawcsv=download(page,"#csv",out/"comparison.csv")
        assert len(list(csv.DictReader(rawcsv.decode().splitlines())))==141
        assert "Same-source" in l("#refBadge").inner_text()
        page.evaluate("window.scrollTo(0,0)");page.screenshot(path=out/"scenario-desktop.png");l("#chartMetric").select_option("relative");assert "47.6212%" in l("#bars").inner_text();page.screenshot(path=out/"scenario-relative.png");l("#chartMetric").select_option("mae")
        page.set_viewport_size({"width":390,"height":844});l("#lang").select_option("zh-CN");l("#results").scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        page.screenshot(path=out/"scenario-mobile.png")
        l("#lang").select_option("en")
        l("#editSetup").click();l("#refUnit").fill("kWh");assert l("#results").is_hidden() and l("#run").is_disabled()
        l("#confirm").check();l("#refConfirm").check();l("#run").click();expect(l("#status")).to_contain_text("exactly match");assert l("#results").is_hidden()
        l("#refFile").set_input_files({"name":"bad.csv","mimeType":"text/csv","buffer":b"single\n"});expect(l("#refStatus")).to_contain_text("Blocked");l("#confirm").check();assert l("#run").is_disabled()
        l("#clearRef").click();l("#confirm").check();l("#run").click();expect(l("#results")).to_be_visible();no=json.loads(download(page,"#evidence",out/"no-reference.json"));assert no["sample"]["reference_scored_n"] is None and no["models"][0]["reference_metrics"] is None
        ctx.close()
        # Restore definitions from actual downloaded evidence and verify exact old source bytes.
        ctx,page=context();l=page.locator;file(page,model,ref);l("#savedFile").locator("..").locator("summary").click()
        l("#savedFile").set_input_files(out/"evidence.json");expect(l("#restore")).to_be_enabled();l("#restore").click()
        assert not l("#confirm").is_checked() and not l("#refConfirm").is_checked()
        l("#confirm").check();l("#refConfirm").check();l("#verify").click();expect(l("#status")).to_contain_text("recomputed and matched")
        assert download(page,"#evidence",out/"verified.json")==evidence
        l("#editSetup").click();bad=json.loads(evidence);bad["sample"]["common_n"]=1;(out/"tampered.json").write_text(json.dumps(bad),encoding="utf-8")
        l("#savedFile").set_input_files(out/"tampered.json");expect(l("#savedStatus")).to_contain_text("tampered.json");l("#verify").click();expect(l("#status")).to_contain_text("seal mismatch");assert l("#results").is_hidden()
        # valid schema but changed source bytes cannot verify
        changed=out/"changed.csv";changed.write_bytes(model.read_bytes().replace(b"Uniform",b"Uniform",1)+b"extra,1,1,1\r\n")
        l("#scenarioFile").set_input_files(changed);expect(l("#fileStatus")).to_contain_text("changed.csv")
        l("#savedFile").set_input_files(out/"evidence.json");expect(l("#savedStatus")).to_contain_text("evidence.json");l("#restore").click();l("#confirm").check();l("#refConfirm").check();l("#verify").click();expect(l("#status")).to_contain_text("differs")
        ctx.close()
        # A constructed separate reference validates plumbing only, not empirical independence.
        synthetic=out/"synthetic-models.csv";synthetic.write_text("id,A,B,C\n001,10,12,11\n002,0,2,1\n003,20,,20\n004,5,8,6\n005,,7,6\n006,3,3,3\n",encoding="utf-8")
        synthetic_ref=out/"synthetic-reference.csv";synthetic_ref.write_text("id,value\n001,13\n002,0\n003,22\n004,\n005,10\n999,99\n",encoding="utf-8")
        ctx,page=context();l=page.locator;file(page,synthetic,synthetic_ref);declarations(page,["A","B","C"],"independent");l("#refSource").fill("Synthetic independent-reference test fixture; not a measured dataset");l("#confirm").check();l("#refConfirm").check();l("#run").click();expect(l("#results")).to_be_visible()
        rr=json.loads(download(page,"#evidence",out/"synthetic-evidence.json"));assert (rr["sample"]["roster_n"],rr["sample"]["common_n"],rr["sample"]["reference_scored_n"])==(6,4,2);assert rr["sample"]["reference_outside_roster_ids"]==["999"]
        assert rr["models"][0]["reference_metrics"]["relative_count"]==1 and all(m["reference_metrics"]["mae"]==1.5 for m in rr["models"])
        l("#rowDetails summary").click();l("#sort").select_option("missing");assert l("#rows tbody tr").count()==4
        ctx.close();b.close()
    assert not errors and not external,(errors,external)
    print(json.dumps({"public_same_source":r["sample"],"metrics":expected,"synthetic_reference":rr["sample"],"browser_errors":errors,"external_requests":external},indent=2))
if __name__=="__main__":main()
