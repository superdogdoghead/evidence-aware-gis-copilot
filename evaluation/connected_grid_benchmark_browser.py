"""Real public Flensburg cross-scale UI and independent row/group verification."""
import argparse,csv,io,json,zipfile,hashlib,math
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def cut(z,res,path):
    with zipfile.ZipFile(z) as f:
        n=next(n for n in f.namelist() if f"_{res}-Gitter.csv" in n)
        with f.open(n) as src,path.open("wb") as dst:
            h=next(src);dst.write(h);header=next(csv.reader([h.decode("utf-8-sig")],delimiter=";"))
            ix,iy=header.index("x_mp_"+res),header.index("y_mp_"+res)
            for line in src:
                r=next(csv.reader([line.decode("utf-8")],delimiter=";"))
                if 4282000<=int(r[ix])<4285000 and 3519000<=int(r[iy])<3520000:dst.write(line)
def read(path,res):
    with path.open(encoding="utf-8-sig") as src:
        rows=list(csv.DictReader(src,delimiter=";"))
    def dec(v):return int(v) if v.isdigit() else 0 if v in ("-","\u2013","\u2212") else None
    return [(r["GITTER_ID_"+("100M" if res=="100m" else "1km")],int(r["x_mp_"+res]),int(r["y_mp_"+res]),dec(r["Vor1919"])) for r in rows]
def main():
    a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("case",type=Path);a.add_argument("chrome",type=Path);p=a.parse_args()
    out=p.out.resolve();out.mkdir(parents=True,exist_ok=True);case=p.case.resolve()
    fine=out/"flensburg-fine.csv";coarse=out/"flensburg-coarse.csv";cut(case/"census.zip","100m",fine);cut(case/"census.zip","1km",coarse)
    f=read(fine,"100m");c=read(coarse,"1km")
    assert len(f)==141 and len(c)==3 and sum(x[3] for x in f)==330 and sum(x[3] for x in c)==376
    rawpair=case/"browser-output"/"validation.json";target=case/"target.geojson";pair=json.loads(rawpair.read_text(encoding="utf8"));rows={r["stable_id"]:r for r in pair["rows"]}
    assert len(rows)==len(f)
    errors=[];external=[];sizes={};root=Path(__file__).resolve().parents[1]
    with serve(root,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
        for w in (1600,390):
            ctx=browser.new_context(viewport={"width":w,"height":1000 if w>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/home");page.locator('a.guided-card[data-task="guided-grid"]').click();page.wait_for_load_state("networkidle");l=page.locator
            l("#lang").select_option("zh-CN")
            l("#source").set_input_files(fine);l("#csvSetup").wait_for(state="visible");l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]");l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible")
            l("#csOpen").click();l("#crossScalePanel").wait_for(state="visible")
            l("#csCoarseInput summary").click();l("#csCoarseFile").set_input_files(coarse);page.get_by_text(coarse.name,exact=True).wait_for();l("#csPreset").click()
            l("#csIndicator").fill("Vor1919 buildings with residential space");l("#csUnit").fill(pair["config"]["observation_unit"]);l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis Zensus2022 building decade, original published 100m and 1km rows; same-source not independent truth")
            l("#csConnectedInput summary").click();l("#csConnectedMode").check();ras=case/"residential-footprint-density.tif";l("#csWeightFile").set_input_files(ras);page.get_by_text(ras.name,exact=True).wait_for();l("#csWeightMode").select_option("density");l("#csWeightUnit").fill("mapped residential footprint fraction");l("#csWeightReference").fill("OSM current mapped residential footprint fraction, not fitted to 2022 observed values")
            l("#csWeightConfirm").check();assert l("#csPairInput").is_hidden()
            assert l("#csPairFile").input_value()=="" and l("#csTargetFile").input_value()==""
            l("#csConfirm").check();l("#csRun").click();page.get_by_text("核对完成。",exact=True).wait_for(timeout=60000)
            def download(button,path):
                with page.expect_download() as h:l(button).click()
                h.value.save_as(path);return path.read_bytes()
            eb=download("#csJSON",out/f"reconcile-{w}.json");r=json.loads(eb)
            assert r["totals"]["expected"]==300 and r["totals"]["published"]==141 and r["totals"]["unpublished"]==159 and r["totals"]["zero"]==93 and r["totals"]["positive"]==48
            assert r["totals"]["fine_published_total"]==330 and r["totals"]["official_coarse_total"]==376 and r["totals"]["comparable_difference"]==-46
            assert r["fine_csv_bytes_sha256"]==hashlib.sha256(fine.read_bytes()).hexdigest() and r["coarse_binding"]["csv_bytes_sha256"]==hashlib.sha256(coarse.read_bytes()).hexdigest()
            assert r["controlled_benchmark"]["mode"]=="same_source_controlled_published_support"
            assert r["controlled_benchmark"]["balance"]["source_total"]==330
            assert r["controlled_benchmark"]["balance"]["uniform"]["allocated"]==330 and r["controlled_benchmark"]["balance"]["auxiliary"]["allocated"]==330
            for variant in ["uniform","auxiliary"]:
                for metric in ("mae","rmse","bias","mean_absolute_relative_error"):assert math.isclose(r["paired_import"]["full_metrics"][variant][metric],pair["metrics"][variant][metric],abs_tol=1e-8)
            l("#csControlledArtifacts summary").click()
            artifacts={}
            for id,k in [("csAllocationJSON","allocation_json"),("csPairedJSON","paired_json"),("csSourceGeo","source_geojson"),("csTargetGeo","target_geojson"),("csObservationCSV","observation_csv")]:
                b=download("#"+id,out/f"{k}-{w}.dat");artifacts[k]=b
                assert hashlib.sha256(b).hexdigest()==r["controlled_benchmark"]["artifact_sha256"][k]
            tg=json.loads(artifacts["target_geojson"]);assert len(tg["features"])==141 and all("Vor1919" not in a["properties"] for a in tg["features"])
            sr=json.loads(artifacts["source_geojson"]);assert sum(a["properties"]["published_fine_total"] for a in sr["features"])==330
            pp=json.loads(artifacts["paired_json"]);assert len(pp["pair_sample"])==141
            for rr in pp["rows"]:
                for variant in ["uniform","auxiliary"]:assert math.isclose(rr["models"][variant]["estimate"],rows[rr["stable_id"]]["models"][variant]["estimate"],abs_tol=1e-8)

            for g in r["groups"]:
                xmin,ymin,xmax,ymax=g["native_bounds_xy"];ff=[x for x in f if xmin<=x[1]<xmax and ymin<=x[2]<ymax];cc=[x for x in c if xmin<=x[1]<xmax and ymin<=x[2]<ymax];assert len(cc)==1
                assert len(ff)==g["published"] and g["unpublished"]==100-len(ff) and g["fine_published_total"]==sum(x[3] for x in ff) and g["official_coarse_value"]==cc[0][3]
                assert g["published_difference"]==sum(x[3] for x in ff)-cc[0][3]
                for variant in ["uniform","auxiliary"]:
                    err=[rows[x[0]]["models"][variant]["estimate"]-x[3] for x in ff];rel=[abs(rows[x[0]]["models"][variant]["estimate"]-x[3])/x[3] for x in ff if x[3]>0];m=g["paired_metrics"][variant]
                    assert m["scored"]==len(err) and m["relative_count"]==len(rel)
                    for k,v in [("mae",sum(map(abs,err))/len(err)),("rmse",math.sqrt(sum(e*e for e in err)/len(err))),("bias",sum(err)/len(err))]:assert math.isclose(m[k],v,abs_tol=1e-8),(k,m,v)
                    assert m["mean_absolute_relative_error"] is None if not rel else math.isclose(m["mean_absolute_relative_error"],sum(rel)/len(rel),abs_tol=1e-8)
            assert sum(a["publication_state"]=="unpublished" and a["model_errors"] is None for a in r["cells"])==159
            sizes[w]=page.evaluate("()=>[innerWidth,document.documentElement.scrollWidth]");assert sizes[w][1]<=sizes[w][0]+1,sizes[w]
            l("#csMapMode").select_option("auxiliary");l("#csMap").scroll_into_view_if_needed();page.screenshot(path=out/f"cross-scale-{w}.png");l("#csMapMode").select_option("publication");l("#csMap").scroll_into_view_if_needed();page.screenshot(path=out/f"publication-{w}.png")
            if w==1600:
                l("#csTable tbody tr").nth(1).click();assert "4283/3519" in l("#csSelected").inner_text()
                l("#csSavedFile").locator("..").locator("summary").click();l("#csSavedFile").set_input_files(out/f"reconcile-{w}.json");l("#csVerify").click();page.get_by_text("重算与已保存证据一致。",exact=True).wait_for(timeout=60000)
                assert download("#csJSON",out/"reopen.json")==eb
                l("#csWeightReference").fill("Changed metadata");assert l("#csJSON").is_disabled();l("#csWeightConfirm").check();l("#csConfirm").check();l("#csVerify").click();page.get_by_text("differs from current original inputs",exact=False).wait_for();assert l("#csJSON").is_disabled()
            ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    assert (out/"reconcile-1600.json").read_bytes()==(out/"reconcile-390.json").read_bytes()
    print(json.dumps({"totals":r["totals"],"groups":r["groups"],"sizes":sizes,"errors":errors,"external":external},indent=2))
if __name__=="__main__":main()
