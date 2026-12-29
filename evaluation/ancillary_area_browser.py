"""Offline real-browser acceptance, including source bytes, rebind and GIS download.

Public NYC/TIGER records used in a hypothetical support-mask scenario, never
presented as complete building coverage or validated population estimates.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import math
import sys
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform
from pyproj import CRS, Transformer
from playwright.sync_api import sync_playwright
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tests"))
from test_ancillary_area import inputs

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def close(a,b,abs_tol=1e-5):
    assert math.isclose(a,b,rel_tol=1e-9,abs_tol=abs_tol),(a,b)

def independent(source,target,aux,result):
    project=Transformer.from_crs("EPSG:4326",CRS.from_user_input(result["metadata"]["area_crs"]),always_xy=True).transform
    sg=[transform(project,shape(f["geometry"])) for f in source["features"]]
    tg=[transform(project,shape(f["geometry"])) for f in target["features"]]
    wg=[transform(project,shape(f["geometry"])) for f in aux["features"]]
    # For the equal-density union mask, calculate via independent union/clip
    mask=unary_union(wg)
    estimates=[0.0]*len(tg);uniform=[0.0]*len(tg);residual=0.0
    for g,f in zip(sg,source["features"]):
        mass=f["properties"]["POP100"];support=g.intersection(mask);base=support.area
        used=0
        for j,t in enumerate(tg):
            v=mass*support.intersection(t).area/base
            estimates[j]+=v;used+=v;uniform[j]+=mass*g.intersection(t).area/g.area
        residual+=mass-used
    for j,row in enumerate(result["targets"]):
        if row["ancillary_estimate"] is None:close(estimates[j],0);close(uniform[j],0)
        else:close(row["ancillary_estimate"],estimates[j]);close(row["uniform_estimate"],uniform[j])
    close(result["totals"]["ancillary_residual"],residual)
    return {"independent_target_estimates":estimates,"independent_uniform_estimates":uniform,"independent_residual":residual}

def main():
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("samples",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);samples=a.samples.resolve()
    errors=[];external=[];results={};geometry=[]
    sa,ta,aa,config=inputs()
    files=[]
    for k,obj in zip(("source","target","ancillary"),(sa,ta,aa)):
        fn=out/("synthetic-"+k+".geojson");fn.write_text(json.dumps(obj,indent=2));files.append(fn)
    source=samples/"census-tracts.geojson";target=samples/"voting-districts.geojson";buildings=samples/"nyc-primary.geojson"
    s,t,b=[json.loads(f.read_text()) for f in (source,target,buildings)]
    mask=unary_union([shape(f["geometry"]) for f in b["features"]]);assert mask.is_valid
    # Deliberately dissolve the small public footprint sample, not automatically
    # heal raw inputs. The supplied support is a *hypothetical* scenario only.
    aux={"type":"FeatureCollection","features":[{"type":"Feature","id":"scenario-dissolved-sample","geometry":mapping(mask),"properties":{}}]}
    maskfile=out/"public-hypothetical-mask.geojson";maskfile.write_text(json.dumps(aux))
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        def start(width=1600,lang="en"):
            ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.goto(url+"/ancillary-area");page.wait_for_load_state("networkidle")
            if lang=="zh-CN":page.locator("#lang").select_option(lang)
            return ctx,page
        def upload(p,paths):
            for k,fn in zip(("source","target","ancillary"),paths):
                p.locator("#"+k).set_input_files(fn)
                p.get_by_text(fn.name,exact=True).wait_for()
        def setup(page,cfg):
            l=page.locator
            for key,field in (("source_crs","sourceCRS"),("target_crs","targetCRS"),("ancillary_crs","ancillaryCRS")):
                if l("#"+field).input_value()!=cfg[key]:
                    l("details").first.locator("summary").click();l("#"+field).fill(cfg[key])
            for key,field in (("field","field"),("weight_mode","mode"),("coverage_mode","coverage")):
                l("#"+field).select_option(cfg[key])
            l("#unit").fill(cfg["value_unit"])
            if cfg["weight_mode"]=="density":
                l("#weightField").select_option(cfg["weight_field"]);l("#weightUnit").fill(cfg["weight_unit"])
            l("#reference").fill(cfg["metadata_reference"]);assert l("#run").is_disabled()
            l("#confirm").check();assert l("#run").is_enabled()
        def download(page,btn,fn):
            with page.expect_download() as h:page.locator("#"+btn).click()
            h.value.save_as(out/fn);return out/fn
        def check_size(page,label):
            m=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})")
            assert m["scrollWidth"]<=m["width"]+1,(m,label);geometry.append({**m,"label":label})
        ctx,page=start();l=page.locator
        upload(page,files);setup(page,config);l("#run").click();l("#results").wait_for(state="visible")
        page.evaluate("document.querySelector('aside').scrollTop=0");check_size(page,"synthetic desktop");page.screenshot(path=out/"weighted-synthetic-desktop.png")
        ef=download(page,"evidence","synthetic-evidence.json")
        gf=download(page,"geojson","synthetic-estimates.geojson")
        cf=download(page,"csv","synthetic-comparison.csv")
        r=json.loads(ef.read_text());tot=r["totals"]
        assert [r["metadata"][key+"_raw_sha256"] for key in ("source","target","ancillary")]==[digest(f) for f in files]
        for v,expect in [(tot["source_total"],120),(tot["uniform_allocated"],80),(tot["uniform_residual"],40),(tot["ancillary_allocated"],60),(tot["ancillary_residual"],60),(r["targets"][0]["ancillary_estimate"],15),(r["targets"][1]["ancillary_estimate"],45)]:close(v,expect)
        geo=json.loads(gf.read_text());cr=list(csv.DictReader(cf.open()))
        assert len(geo["features"])==2 and all(shape(f["geometry"]).is_valid for f in geo["features"])
        assert all(f["properties"]["audit_sha256"]==r["sha256"] for f in geo["features"]) and all(q["audit_sha256"]==r["sha256"] for q in cr)
        for f,ref in zip(geo["features"],r["targets"]):close(f["properties"]["ancillary_estimate"],ref["ancillary_estimate"])
        assert len(cr)==5
        # Reopen through actual file control; tampering source or config locks all exports.
        l("details").filter(has_text="Reopen saved comparison").locator("summary").click();l("#saved").set_input_files(ef);page.get_by_text(ef.name,exact=True).wait_for()
        assert l("#evidence").is_disabled();l("#verify").click();page.get_by_text("Saved evidence recomputed and matched.").wait_for()
        assert download(page,"evidence","synthetic-reopened.json").read_bytes()==ef.read_bytes()
        l("#reference").fill(config["metadata_reference"]+" changed");assert l("#evidence").is_disabled();assert l("#confirm").is_checked() is False
        l("#confirm").check();l("#verify").click();page.get_by_text("Blocked:",exact=False).wait_for();assert l("#evidence").is_disabled()
        l("#restore").click();assert l("#reference").input_value()==config["metadata_reference"] and not l("#confirm").is_checked()
        l("#confirm").check();l("#verify").click();page.get_by_text("Saved evidence recomputed and matched.").wait_for()
        results["synthetic"]={"totals":tot,"target_estimates":[row["ancillary_estimate"] for row in r["targets"]],"sha":r["sha256"],"three_raw_sha_verified":True,"reopen_byte_equal":True,"stale_reopen_blocked":True}
        ctx.close()
        ctx,page=start();l=page.locator
        cfg={**config,"source_crs":"EPSG:4326","target_crs":"EPSG:4326","ancillary_crs":"EPSG:4326","field":"POP100",
             "weight_mode":"mask","weight_field":None,"weight_unit":"1","coverage_mode":"documented_outside_zero",
             "metadata_reference":"Hypothetical scenario using dissolved 39 NYC OTI sample footprints; assumes only this sample has positive support, not a complete census population model. TIGERweb Census2020 source/targets."}
        # Raw public footprints contain overlapping geometry. They must be refused.
        upload(page,[source,target,buildings]);setup(page,cfg);l("#run").click();page.get_by_text("Positive-area ancillary overlap",exact=False).wait_for();assert l("#results").is_hidden()
        # Explicit hypothetical mask, with actual public source/target geometry.
        l("#ancillary").set_input_files(maskfile);page.get_by_text(maskfile.name,exact=True).wait_for();l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible")
        check_size(page,"public desktop");page.screenshot(path=out/"weighted-public-scenario.png")
        real=json.loads(download(page,"evidence","public-scenario-evidence.json").read_text())
        independent_result=independent(s,t,aux,real)
        results["public_hypothetical"]={"input_sha":{p.name:digest(p) for p in (source,target,buildings,maskfile)},"totals":real["totals"],"raw_footprint_overlap_blocked":True,
                                         "target_estimates":[row["ancillary_estimate"] for row in real["targets"]],**independent_result}
        ctx.close()
        ctx,page=start(390,"zh-CN");l=page.locator;l("#demo").click();l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");check_size(page,"mobile Chinese")
        page.screenshot(path=out/"weighted-mobile-zh.png",full_page=True);ctx.close()
        # All existing mode navigation is still reachable and in both languages.
        for route in ("/generic","/point-review?guided=1","/area-allocation","/attribute-transfer","/grid-support"):
            ctx=browser.new_context(viewport={"width":1600,"height":1000});page=ctx.new_page();page.goto(url+route);page.wait_for_load_state("networkidle");assert page.locator('a[href="/ancillary-area"]').count()>=1;ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    report={**results,"viewport":geometry,"external_requests":external,"browser_errors":errors,"note":"Numerical parity and browser behavior only; synthetic scenario and real public geometry, not independent observed population accuracy."}
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=="__main__":main()
