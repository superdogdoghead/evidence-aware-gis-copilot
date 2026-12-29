"""Actual offline Chromium, original TIFF upload, independent rectangular overlap check."""
import argparse
import base64
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np
import rasterio
from shapely.geometry import box,mapping,shape
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from generic_raster_zonal import demo

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def close(a,b,tol=1e-8):assert math.isclose(a,b,abs_tol=tol,rel_tol=1e-9),(a,b)

def public_zones(path):
    with rasterio.open(path) as ds:
        rows,cols=ds.shape; band=ds.read(1);m=ds.read_masks(1)
        # Actual source data; synthetic rectangles around a true NoData boundary
        # and a valid interior. No field measurements or population claims.
        i=300; first=int(np.flatnonzero(m[i]>0)[0]);tr=ds.transform
        def bbox(r0,r1,c0,c1):
            x0,y1=tr*(c0,r0);x1,y0=tr*(c1,r1);return box(x0,y0,x1,y1)
        shapes=[("boundary-window",bbox(i+.2,i+6.7,first-1.6,first+6.3)),
                ("interior-window",bbox(300.4,305.6,350.2,354.7))]
        doc={"type":"FeatureCollection","crs":{"type":"name","properties":{"name":ds.crs.to_string()}},"features":[{"type":"Feature","id":k,"geometry":mapping(g),"properties":{}} for k,g in shapes]}
        cfg={"band":1,"raster_crs":ds.crs.to_string(),"zone_crs":ds.crs.to_string(),"semantics":"intensity","unit":"DN (test imagery)",
             "metadata_reference":"Rasterio 1.4.4 tests/data/RGB.byte.tif published sample, band 1 raw digital number; synthetic rectangular test windows, no physical-unit or validation claim.","confirmed":True}
        return doc,cfg

def independent(path,doc,r):
    out=[]
    with rasterio.open(path) as ds:
        data=ds.read(1);mask=ds.read_masks(1);a,_,c,_,e,f=tuple(ds.transform)[:6]
        for feature,z in zip(doc["features"],r["zones"]):
            x0,y0,x1,y1=shape(feature["geometry"]).bounds
            i0=max(0,math.floor((f-y1)/(-e)));i1=min(ds.height,math.ceil((f-y0)/(-e)))
            j0=max(0,math.floor((x0-c)/a));j1=min(ds.width,math.ceil((x1-c)/a))
            weights=[];values=[];centres=[];area_all=0.0
            for i in range(i0,i1):
                for j in range(j0,j1):
                    left=c+j*a;right=c+(j+1)*a;bottom=f+(i+1)*e;top=f+i*e
                    intersection=max(0,min(right,x1)-max(left,x0))*max(0,min(top,y1)-max(bottom,y0))
                    if intersection<=0:continue
                    area_all+=intersection
                    v=float(data[i,j])
                    if not mask[i,j] or v==ds.nodata or not math.isfinite(v):continue
                    weights.append(intersection);values.append(v)
                    if x0<=c+(j+.5)*a<=x1 and y0<=f+(i+.5)*e<=y1:centres.append(v)
            mean=sum(w*v for w,v in zip(weights,values))/sum(weights)
            centre=sum(centres)/len(centres);area=(x1-x0)*(y1-y0);valid=sum(weights)/area
            close(z["area_statistic"],mean);close(z["center_statistic"],centre);close(z["valid_coverage_fraction"],valid)
            close(z["raster_overlap_m2"],area_all,.0001)
            out.append({"zone":feature["id"],"independent_area_mean":mean,"independent_center_mean":centre,"independent_valid_coverage":valid})
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("public_raster",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    public=a.public_raster.resolve();assert sha(public)=="d7cbe932c7ed74a627706a9e9df99f706df3e5abc7d45a49e9d00677a6b09eb4"
    d=demo();sf=out/"synthetic.tif";sf.write_bytes(base64.b64decode(d["raster_base64"]));zf=out/"synthetic-zones.geojson";zf.write_text(d["zone_raw"],encoding="utf-8")
    pd,pc=public_zones(public);pf=out/"public-test-zones.geojson";pf.write_text(json.dumps(pd),encoding="utf-8")
    errors=[];external=[];sizes={};results={}
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        def start(route="/raster-zonal",width=1600,lang="en"):
            ctx=browser.new_context(viewport={"width":width,"height":1000 if width>500 else 844},accept_downloads=True)
            ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
            page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept());page.goto(url+"/home");page.locator('[data-open="'+{"/generic":"polygon","/point-review?guided=1":"point","/area-allocation":"allocation","/attribute-transfer":"attribute","/grid-support":"grid","/ancillary-area":"weighted","/raster-zonal":"raster"}[route]+'"]').click();page.locator('.tool-detail[open] a[href="'+route+'"]').first.click();page.wait_for_load_state("networkidle")
            if lang=="zh-CN":page.locator("#lang").select_option(lang)
            return ctx,page
        def size(page,label):
            m=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})");sizes[label]=m;assert m["scrollWidth"]<=m["width"]+1,(label,m)
        def upload(page,raster,zones,cfg):
            l=page.locator;l("#raster").set_input_files(raster);page.get_by_text(raster.name,exact=True).wait_for();l("#preflight").wait_for(state="visible")
            l("#zones").set_input_files(zones);page.get_by_text(zones.name,exact=True).wait_for()
            l("#band").select_option(str(cfg["band"]));l("#semantics").select_option(cfg["semantics"]);l("#unit").fill(cfg["unit"]);l("#reference").fill(cfg["metadata_reference"])
            assert l("#rasterCRS").input_value()==cfg["raster_crs"] and l("#zoneCRS").input_value()==cfg["zone_crs"]
            assert l("#run").is_disabled();l("#confirm").check();assert l("#run").is_enabled()
        def download(page,btn,fn):
            with page.expect_download() as h:page.locator("#"+btn).click()
            h.value.save_as(out/fn);return out/fn
        ctx,page=start();l=page.locator;upload(page,sf,zf,d["config"]);l("#run").click();l("#results").wait_for(state="visible")
        size(page,"synthetic");page.evaluate("document.querySelector('aside').scrollTop=0");page.screenshot(path=out/"zonal-synthetic-desktop.png")
        ef=download(page,"evidence","synthetic-zonal-evidence.json");gf=download(page,"geojson","synthetic-zonal.geojson");cf=download(page,"csv","synthetic-zonal.csv")
        r=json.loads(ef.read_text());z=r["zones"][0];close(z["area_statistic"],(10*6400+20*6400+40*4000)/16800);close(z["center_statistic"],70/3);close(z["valid_coverage_fraction"],16800/20800)
        assert r["metadata"]["raster_raw_sha256"]==sha(sf) and r["metadata"]["zone_raw_sha256"]==sha(zf)
        geo=json.loads(gf.read_text());csvrows=list(csv.DictReader(cf.open()));assert len(geo["features"])==3 and len(csvrows)==len(r["zones"])+len(r["cell_evidence"])
        assert all(f["properties"]["audit_sha256"]==r["sha256"] for f in geo["features"]) and all(c["audit_sha256"]==r["sha256"] for c in csvrows)
        assert geo["features"][1]["properties"]["area_statistic"] is None and geo["features"][2]["properties"]["area_statistic"] is None
        l("#mapSelect").select_option("1");assert l("#areaValue").inner_text()=="—"
        l("#reopenPanel summary").click();l("#saved").set_input_files(ef);page.get_by_text(ef.name,exact=True).wait_for();assert l("#evidence").is_disabled();l("#verify").click();page.get_by_text("Saved evidence recomputed and matched.").wait_for()
        assert download(page,"evidence","reopened.json").read_bytes()==ef.read_bytes()
        l("#unit").fill("changed");assert l("#evidence").is_disabled();l("#confirm").check();l("#verify").click();page.get_by_text("Blocked:",exact=False).wait_for()
        l("#restore").click();assert l("#unit").input_value()==d["config"]["unit"] and not l("#confirm").is_checked();l("#confirm").check();l("#verify").click();page.get_by_text("Saved evidence recomputed and matched.").wait_for()
        l("#semantics").select_option("categorical");l("#confirm").check();l("#run").click();l("#categorySummary").wait_for(state="visible")
        assert l("#areaCard").is_hidden();class_r=json.loads(download(page,"evidence","category.json").read_text());assert len(class_r["zones"][0]["classes"])==3
        l("#semantics").select_option("pixel_total");l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");total_r=json.loads(download(page,"evidence","total.json").read_text());close(total_r["zones"][0]["area_statistic"],35.2);close(total_r["zones"][0]["center_statistic"],70)
        results["synthetic"]={"area_mean":z["area_statistic"],"center_mean":z["center_statistic"],"valid_coverage":z["valid_coverage_fraction"],"pixel_total_area":total_r["zones"][0]["area_statistic"],"pixel_total_center":total_r["zones"][0]["center_statistic"],"class_shares":class_r["zones"][0]["classes"],"no_valid_null":True,"outside_null":True,"raster_and_zone_raw_hash":True,"reopen_byte_equal":True,"wrong_config_blocked":True}
        ctx.close()
        ctx,page=start(width=1600);l=page.locator;upload(page,public,pf,pc);l("#run").click();l("#results").wait_for(state="visible")
        real=json.loads(download(page,"evidence","public-evidence.json").read_text())
        independent_result=independent(public,pd,real);assert real["zones"][0]["coverage_status"]=="partial_valid_coverage"
        size(page,"public");page.evaluate("document.querySelector('aside').scrollTop=0");page.screenshot(path=out/"zonal-public-raster.png");results["public"]={"raster_sha256":sha(public),"zone_sha256":sha(pf),"width":real["metadata"]["width"],"height":real["metadata"]["height"],"band":1,"crs":real["metadata"]["raster_crs"],"counts":real["counts"],"independent":independent_result,"actual":[{k:z[k] for k in ("source_id","area_statistic","center_statistic","valid_coverage_fraction","coverage_status")} for z in real["zones"]]}
        ctx.close()
        ctx,page=start(width=390,lang="zh-CN");l=page.locator;l("#demo").click();l("#preflight").wait_for(state="visible");l("#confirm").check();l("#run").click();l("#results").wait_for(state="visible");size(page,"mobile-zh");page.screenshot(path=out/"zonal-mobile-zh.png",full_page=True);ctx.close()
        # Existing navigation / core workflows remain functional.
        for route in ("/generic","/point-review?guided=1","/area-allocation","/attribute-transfer","/grid-support","/ancillary-area"):
            ctx,page=start(route);l=page.locator;assert l('a[href="/raster-zonal"]').count()==1
            if route in ("/area-allocation","/attribute-transfer","/ancillary-area","/grid-support"):
                l("#demo").click()
                if route in ("/grid-support","/ancillary-area"):l("#confirm").check();l("#run").click()
                l("#results").wait_for(state="visible")
                size(page,route)
            ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    report={**results,"viewport":sizes,"external_requests":external,"browser_errors":errors,"scope":"Real Rasterio source raster + synthetic rectangular test polygons, independent arithmetic verification; not empirical accuracy validation."}
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
