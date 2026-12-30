"""Public NYC footprint and complete closed OSM building ways: threshold comparison.
Given downloaded NYC ArcGIS GeoJSON and OSM bbox XML; no private data/API keys.
Run python -B evaluation/threshold_sensitivity_browser.py OUT NYC_RAW OSM_XML --chromium CHROME.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET
import sys
from playwright.sync_api import sync_playwright
from pyproj import Transformer
from shapely.geometry import Polygon,shape
from shapely.ops import transform
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def extract(nyc,osm,out):
    d=json.loads(nyc.read_text(encoding="utf-8"))
    # ArcGIS source query is bbox intersection; preserve only valid polygons, retain original IDs.
    assert "features" in d
    left=[f for f in d["features"] if f.get("geometry") and f["geometry"]["type"] in ("Polygon","MultiPolygon") and shape(f["geometry"]).is_valid]
    root=ET.parse(osm).getroot()
    nodes={n.get("id"):(float(n.get("lon")),float(n.get("lat"))) for n in root.findall("node")}
    right=[]
    for w in root.findall("way"):
        tags={t.get("k"):t.get("v") for t in w.findall("tag")}
        if "building" not in tags or tags["building"] in ("no","false","0"):continue
        refs=[r.get("ref") for r in w.findall("nd")]
        if len(refs)<4 or refs[0]!=refs[-1] or any(r not in nodes for r in refs):continue
        coords=[nodes[r] for r in refs]
        if not Polygon(coords).is_valid:continue
        right.append(dict(type="Feature",id=w.get("id"),properties={"osm_way":w.get("id")},geometry={"type":"Polygon","coordinates":[coords]}))
    for f in left:
        f["id"]=str(f["id"])
    paths=[out/"nyc-primary.geojson",out/"osm-buildings.geojson"]
    for p,rows in zip(paths,(left,right)):
        p.write_text(json.dumps({"type":"FeatureCollection","features":rows},ensure_ascii=False),encoding="utf-8")
    return paths,left,right

def independently(left,right,report):
    tr=Transformer.from_crs("OGC:CRS84",report["analysis_crs"],always_xy=True).transform
    a={str(f["id"]):transform(tr,shape(f["geometry"])) for f in left};b={str(f["id"]):transform(tr,shape(f["geometry"])) for f in right}
    pairs={}
    for ai,x in a.items():
        for bi,y in b.items():
            if x.intersects(y):
                area=x.intersection(y).area
                pairs[(ai,bi)]=(area,area/(x.area+y.area-area),area/x.area,area/y.area)
    def accepted(r):
        return {k for k,(area,iou,p,q) in pairs.items()
                if area>=r["min_area_m2"] and (iou>=r["iou"] or (max(p,q)>=r["larger_fraction"] and min(p,q)>=r["smaller_fraction"]))}
    base=accepted(report["baseline"]["rule"])
    assert len(base)==report["baseline"]["edges"],(len(base),report["baseline"]["edges"])
    summary=[]
    for alt in report["alternatives"]:
        nxt=accepted(alt["rule"])
        expected={**{k:"retained" for k in base&nxt},**{k:"removed" for k in base-nxt},**{k:"added" for k in nxt-base}}
        actual={(str(e["primary_source_id"]),str(e["comparison_source_id"])):e["status"] for e in alt["edges_diff"]}
        assert actual==expected,(list(expected.items())[:3],list(actual.items())[:3])
        assert alt["no_candidate"]==len(a)+len(b)-len({x for x,y in nxt})-len({y for x,y in nxt})
        summary.append({"rule":alt["rule"],"candidate_edges":len(nxt),"added":len(nxt-base),"removed":len(base-nxt),"no_candidate":alt["no_candidate"]})
    return {"raw_intersections":len(pairs),"positive_area":sum(v[0]>0 for v in pairs.values()),"baseline_edges":len(base),"alternatives":summary}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("nyc",type=Path);p.add_argument("osm",type=Path);p.add_argument("--chromium",type=Path,required=True);a=p.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);paths,left,right=extract(a.nyc,a.osm,out)
    errors=[];external=[]
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(a.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        ctx=browser.new_context(viewport={"width":1600,"height":960},accept_downloads=True)
        def route(r):
            if r.request.url.startswith(url+"/"):r.continue_()
            else:external.append(r.request.url);r.abort()
        ctx.route("**/*",route);page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(url+"/home");page.locator('[data-open="polygon"]').click();page.locator('a.open[href="/generic"]').click();loc=page.locator;page.wait_for_load_state("networkidle");page.set_default_timeout(12000)
        def wait(ok=True):
            loc("body:not([inert])").wait_for()
            if ok: assert not loc("#message.warn").count(),loc("#message").inner_text()
        def click(id,ok=True):loc("#"+id).click();wait(ok)
        for i,path in enumerate(paths):
            loc("#uploads input[type=file]").nth(i).set_input_files(path);wait()
            page.get_by_text("Open layer",exact=True).click();wait()
        click("checkSpatial")
        # A manual review remains bound to the baseline before, during and after sensitivity.
        loc("#side select").select_option("Needs investigation");loc("#side textarea").fill("Baseline review retained")
        baseline=page.evaluate("view.project.snapshot.sha256")
        click("thresholdOpen");loc("#thresholdAdd").click()
        # Explicit third scenario. Default S1 isolates IoU; S2 passes both stricter coverage limits.
        click("thresholdRun");loc("#thresholdResults").wait_for()
        assert page.evaluate("view.project.snapshot.sha256")==baseline
        assert loc("#side textarea").input_value()=="Baseline review retained"
        assert loc("#side").is_hidden()
        def download(text,name):
            with page.expect_download() as h:loc("#thresholdResults").get_by_role("button",name=text,exact=True).click()
            f=out/name;h.value.save_as(f);return f
        evidence=download("Evidence JSON","sensitivity.json")
        report=json.loads(evidence.read_text(encoding="utf-8"));ind=independently(left,right,report)
        features=list(csv.DictReader(download("Features CSV","features.csv").open(encoding="utf-8")))
        edges=list(csv.DictReader(download("Links CSV","links.csv").open(encoding="utf-8")))
        assert len(features)==(len(left)+len(right))*3 and all(r["evidence_sha256"]==report["sha256"] for r in features+edges)
        assert not loc("#thresholdLegend").is_hidden()
        loc("#thresholdResults select").select_option("2")
        geo=json.loads(download("Map GeoJSON","sensitivity-map.geojson").read_text(encoding="utf-8"))
        assert len(geo["features"])==len(left)+len(right) and all(f["properties"]["scenario"]=="S3" and f["properties"]["evidence_sha256"]==report["sha256"] for f in geo["features"])
        # Click an actual feature using the rendered map hit-test.
        page.wait_for_timeout(200)
        pos=page.evaluate("""() => {const a=map.shapes.alkis.values().next().value.bounds;
          for(let i=1;i<10;i++)for(let j=1;j<10;j++){let p=map.pixelAt(a[0]+(a[2]-a[0])*i/10,a[1]+(a[3]-a[1])*j/10);
          if(p[0]>0&&p[1]>0&&p[0]<map.size().width&&p[1]<map.size().height&&map.findHits(...p).length)return {x:p[0],y:p[1]};}
          return null;}""")
        assert pos
        loc("#canvas").click(position=pos);assert "Links:" in loc("#thresholdPick").inner_text()
        loc("#language").select_option("zh-CN")
        loc("#thresholdResults").scroll_into_view_if_needed();page.screenshot(path=out/"sensitivity-zh.png")
        assert "候选敏感性" in loc("#thresholdResults").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.set_viewport_size({"width":390,"height":844});loc("#thresholdResults").scroll_into_view_if_needed();page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=out/"sensitivity-mobile-zh.png")
        page.set_viewport_size({"width":1600,"height":960});loc("#language").select_option("en")
        click("thresholdOpen");loc("#thresholdReopen").set_input_files(evidence);wait();assert download("Evidence JSON","reopen.json").read_bytes()==evidence.read_bytes()
        click("thresholdOpen");loc("#thresholdSchemes input").first.fill(".72");assert loc("#thresholdResults").is_hidden()
        loc("#thresholdRun").click();wait();assert loc("#thresholdResults").is_visible()
        # Baseline rule edits invalidate current sensitivity; cannot export old results.
        click("thresholdOpen");loc("#settings > details > summary").click();loc("#iou").fill(".6")
        assert loc("#thresholdResults").is_hidden() and loc("#thresholdOpen").is_hidden()
        assert page.evaluate("view.project.reviews[view.project.selected].note")== "Baseline review retained"
        browser.close()
    assert not errors and not external,(errors,external)
    result=dict(source_counts=[len(left),len(right)],input_sha256=[sha(x) for x in paths],
                independent=ind,baseline=report["baseline"],evidence_sha256=report["sha256"],
                review_preserved=True,reopen_byte_equal=True,stale_export_hidden=True,
                mobile_no_overflow=True,external_requests=external,browser_errors=errors)
    (out/"report.json").write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps(result,indent=2))

if __name__=="__main__":main()
