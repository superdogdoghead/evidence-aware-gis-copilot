"""Actual browser and public subset evidence; pass downloaded Destatis ZIP and Chrome."""
import argparse, csv, io, json, zipfile, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def main():
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("zip",type=Path);a.add_argument("chrome",type=Path);p=a.parse_args()
    out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
    scope=[42820,35190,42850,35200];f=out/"flensburg-scoped.csv"
    with zipfile.ZipFile(p.zip) as z:
        n=next(n for n in z.namelist() if "_100m-Gitter.csv" in n)
        with z.open(n) as src,f.open("wb") as dst:
            h=next(src);dst.write(h);header=next(csv.reader([h.decode("utf-8-sig")],delimiter=";"))
            ix,iy=header.index("x_mp_100m"),header.index("y_mp_100m");count=0
            for line in src:
                r=next(csv.reader([line.decode("utf-8")],delimiter=";"))
                x,y=int(r[ix]),int(r[iy])
                if 4282000<=x<4285000 and 3519000<=y<3520000:dst.write(line);count+=1
    assert count==141,count
    with f.open(encoding="utf-8-sig") as ds:
        rows=list(csv.DictReader(ds,delimiter=";"))
        def dec(v):return int(v) if v.isdigit() else 0 if v in ("-","\u2013","\u2212") else None
        values={r["GITTER_ID_100M"]:dec(r["Vor1919"]) for r in rows}
    assert len(values)==141 and all(v is not None for v in values.values()) and sum(values.values())==330
    errors=[];external=[];sizes={}
    root=Path(__file__).resolve().parents[1]
    with serve(root,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
        for w in (1600,390):
            ctx=browser.new_context(viewport={"width":w,"height":1000 if w>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/grid-support");page.wait_for_load_state("networkidle");l=page.locator
            l("#lang").select_option("zh-CN")
            l("#source").set_input_files(f);l("#csvSetup").wait_for(state="visible");l("#csvZensus").click();l("#csvScope").fill(json.dumps(scope));l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible",timeout=60000)
            assert l("#count").inner_text()=="141"
            assert "159" in l("#csvCoverageSummary").inner_text()
            def get(button,path):
                with page.expect_download() as h:l(button).click()
                h.value.save_as(path)
                return path.read_bytes()
            eb=get("#evidence",out/f"evidence-{w}.json");gb=get("#support",out/f"support-{w}.geojson")
            e=json.loads(eb);g=json.loads(gb);cv=e["csv_conversion"]
            assert cv["csv_bytes_sha256"]==hashlib.sha256(f.read_bytes()).hexdigest()
            assert cv["unpublished_cells"]==159 and cv["expected_cells"]==300
            assert {a["id"]:a["properties"]["Vor1919"] for a in g["features"]}==values
            assert len(g["features"])==141 and all(a["state"]=="unpublished" for a in cv["unpublished"])
            sizes[w]=page.evaluate("()=>[innerWidth,document.documentElement.scrollWidth]")
            assert sizes[w][1]<=sizes[w][0]+1,sizes[w]
            if w==1600:
                page.screenshot(path=out/"grid-desktop.png");l("#gridInspect").evaluate("(e)=>e.open=true");l("#gridInspect").scroll_into_view_if_needed();page.screenshot(path=out/"id-detail.png")
            else: l("#gridMap").scroll_into_view_if_needed();page.screenshot(path=out/"grid-mobile.png")
            if w==1600:
                target=out/"first-target.geojson";target.write_text(json.dumps({**g,"features":[g["features"][0]]}),encoding="utf-8")
                l("#flowStart").click();l("#flowSetup").wait_for(state="visible");l("#flowTarget").set_input_files(target);page.get_by_text(target.name,exact=True).wait_for()
                l("#flowField").select_option("Vor1919");l("#flowUnit").fill("buildings");l("#flowMethod").select_option("uniform");l("#flowConfirm").check();l("#flowRun").click();l("#flowOutcome").wait_for(state="visible",timeout=60000)
                flow=out/"workflow.json";rb=get("#flowEvidence",flow);r=json.loads(rb)
                assert abs(r["downstream_result"]["totals"]["source_total"]-330)<1e-8
                assert r["grid_evidence"]["csv_conversion"]["unpublished_cells"]==159
                l("#flowReopenPanel summary").click();l("#flowSaved").set_input_files(flow);page.get_by_text(flow.name,exact=True).wait_for();l("#flowVerify").click();page.wait_for_timeout(1000)
                l("#flowEvidence").wait_for(state="visible");assert l("#flowEvidence").is_enabled()
                assert get("#flowEvidence",out/"workflow-reopened.json")==rb
                l("#flowBack").click()
            l("#csvScope").fill(json.dumps([42820,35190,42821,35191]));assert l("#evidence").is_disabled();l("#csvConfirmed").check();l("#run").click();page.get_by_text("outside stated support",exact=False).wait_for();assert l("#support").is_disabled()
            ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    assert (out/"evidence-1600.json").read_bytes()==(out/"evidence-390.json").read_bytes()
    print(json.dumps({"csv_rows":count,"published_total":sum(values.values()),"unpublished":159,"expected":300,"input_sha256":hashlib.sha256(f.read_bytes()).hexdigest(),"source_zip_sha256":hashlib.sha256(p.zip.read_bytes()).hexdigest(),"sizes":sizes,"errors":errors,"external":external,"byte_identical_rebuilt":True}))
if __name__=="__main__":main()
