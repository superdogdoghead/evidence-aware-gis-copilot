"""Actual P13 browser, prior project handoff comparison, independent metadata oracle."""
import argparse,hashlib,json,math
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from shapely.geometry import shape
from collections import Counter
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def oracle(path):
    d=json.loads(path.read_text());features=d["features"];valid=[]
    for f in features:
        g=f.get("geometry")
        if g is not None:
            geom=shape(g)
            if geom.is_valid and not geom.is_empty:valid.append(geom.bounds)
    ids=Counter(f["id"] for f in features if f.get("id") is not None)
    all_fields=set().union(*(set(f.get("properties") or {}) for f in features))
    return dict(features=len(features),valid=len(valid),invalid=len(features)-len(valid),
                duplicate_ids=sum(n for n in ids.values() if n>1),field_total=len(all_fields),
                bounds=[min(v[0] for v in valid),min(v[1] for v in valid),max(v[2] for v in valid),max(v[3] for v in valid)])
def poly(x=10,y=50):return {"type":"Polygon","coordinates":[[[x,y],[x+.01,y],[x+.01,y+.01],[x,y+.01],[x,y]]]}
def feature(i,g,p):return {"type":"Feature","id":i,"geometry":g,"properties":p}
def fixture(out,name,features,**extra):
    path=out/name;path.write_text(json.dumps({"type":"FeatureCollection","features":features,**extra}));return path
def download(pg,selector):
    with pg.expect_download() as h:pg.locator(selector).click()
    return Path(h.value.path()).read_bytes()
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","polygon","point","chrome"):a.add_argument(k,type=Path)
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 primary=p.polygon.resolve()/"nyc-primary.geojson";comp=p.polygon.resolve()/"osm-buildings.geojson";points=p.point.resolve()/"osm-tagged-points.geojson"
 x=fixture(out,"fictional-A.geojson",[feature("a",poly(),{"property_id":"p","height_m":10,"label":None}),feature("a",poly(),{"property_id":"p","height_m":None,"label":" "}),feature(None,None,{"height_m":2})])
 y=fixture(out,"fictional-B.geojson",[feature("b",poly(11,51),{"property_id":"q","height_kWh":5})])
 null=fixture(out,"unknown-crs.geojson",[feature("n",poly(),{})],crs=None)
 bad=fixture(out,"projected-undeclared.geojson",[feature("n",poly(500000,5500000),{})])
 broken=out/"bad.geojson";broken.write_text("invalid json")
 altered={"name":primary.name,"mimeType":"application/geo+json","buffer":primary.read_bytes()+b" "}
 errors=[];external=[];report={}
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  def context(url):
   c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True)
   c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
   c.on("dialog",lambda d:d.accept())
   return c
  def project(c,url,health,files):
   pg=c.new_page();pg.goto(url+"/");pg.locator("#lang").select_option("en")
   if health:pg.get_by_role("link",name="Check your data first",exact=False).click()
   else:pg.locator('a[href="/project"]').click()
   pg.locator("#sourceFiles").set_input_files(files)
   expect(pg.locator("#sourceFiles")).to_be_enabled(timeout=60000)
   expect(pg.locator("#inventory .source-card")).to_have_count(len(files),timeout=60000)
   return pg
  def polygon(c,pg):
   with c.expect_page() as h:pg.locator("#launchPolygon").click()
   child=h.value;expect(child.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
   child.locator("#checkSpatial").click();expect(child.locator("#reviewOverview")).to_be_visible(timeout=60000)
   return child,child.evaluate("view.project.snapshot.sha256")
  c=context(base);pg=project(c,base,False,[primary,comp]);base_child,base_sha=polygon(c,pg);c.close()
  c=context(new);pg=project(c,new,True,[primary,comp]);expect(pg.locator("#inventory .health-card")).to_have_count(2)
  pg.screenshot(path=out/"nyc-health-en.png",full_page=True)
  computed=pg.evaluate("[...sourceHealth.values()]");independent=[oracle(primary),oracle(comp)]
  for h,ref in zip(computed,independent):
   for k in ("features","valid","invalid","field_total"):assert h[k]==ref[k],(k,h[k],ref[k])
   assert h["ids"]["duplicate_rows"]==ref["duplicate_ids"]
   assert all(math.isclose(a,b,abs_tol=1e-10) for a,b in zip(h["bounds"],ref["bounds"]))
  assert pg.locator("#healthOverview [data-pair='overlap']").count()==1
  report["nyc"]=independent
  pg.locator("#sourceFiles").set_input_files(altered);expect(pg.locator("#healthFailures .rejected")).to_have_count(1)
  assert len(pg.evaluate("[...sourceHealth.values()]"))==2
  child,actual=polygon(c,pg);assert actual==base_sha
  # The same bytes stay bound to the health tab; child produces original snapshot.
  child.locator("#recordProjectRun").click();expect(pg.locator("#runs .run-row")).to_have_count(1)
  # Another child is independent while first remains usable.
  child2,actual2=polygon(c,pg);assert actual2==actual
  child.locator("#deliver").click();assert len(download(child,"#save"))>0
  report.update(polygon_snapshot=actual,baseline_snapshot=base_sha,one_picker_both_project_and_health=True,wrong_same_name_rejected=True)
  pg.locator("#lang").select_option("zh-CN");pg.set_viewport_size({"width":390,"height":844});assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
  pg.screenshot(path=out/"nyc-health-mobile-zh.png",full_page=True);c.close()
  c=context(new);pg=project(c,new,True,[x,y]);expect(pg.locator("[data-code='unit_hint_conflict']")).to_be_visible()
  expect(pg.locator("[data-pair='disjoint']")).to_be_visible()
  expect(pg.locator("#inventory [data-code='duplicate_ids']")).to_be_visible()
  expect(pg.locator("#inventory [data-code='invalid_geometry']")).to_be_visible()
  pg.locator("#inventory .health-details summary").first.click()
  pg.get_by_role("combobox",name="Check stable ID property").first.select_option("property_id");expect(pg.locator("#status")).to_contain_text("Declared ID property checked")
  assert pg.evaluate("[...sourceHealth.values()][0].ids.field")=="property_id"
  pg.locator("#sourceFiles").set_input_files([null,bad,broken]);expect(pg.locator("#healthFailures .rejected")).to_have_count(3,timeout=60000)
  assert pg.locator("#inventory .source-card").count()==2
  pg.locator("#healthHistoryTitle").click();expect(pg.locator("#healthFailures [data-code='crs_unresolved']")).to_be_visible()
  expect(pg.locator("#healthFailures [data-code='invalid_geometry']")).to_be_visible()
  pg.screenshot(path=out/"fictional-risks.png",full_page=True)
  pg.locator("#lang").select_option("zh-CN");pg.screenshot(path=out/"fictional-risks-zh.png",full_page=True);c.close()
  c=context(base);pg=project(c,base,False,[points,primary])
  with c.expect_page() as h:pg.locator("#launchPoint").click()
  pt=h.value;expect(pt.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  pt.locator("#semantics").select_option("representative");pt.locator("#analyze").click();pt.locator("#results").wait_for(timeout=60000)
  pointSha=pt.evaluate("result.sha256");pointEvidence=download(pt,"#jsonExport");c.close()
  c=context(new);pg=project(c,new,True,[points,primary])
  with c.expect_page() as h:pg.locator("#launchPoint").click()
  pt=h.value;expect(pt.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
  pt.locator("#semantics").select_option("representative");pt.locator("#analyze").click();pt.locator("#results").wait_for(timeout=60000)
  assert pt.evaluate("result.sha256")==pointSha and download(pt,"#jsonExport")==pointEvidence
  report.update(point_snapshot=pointSha,point_evidence_sha=sha(pointEvidence),point_reference=oracle(points))
  c.close();b.close()
 report.update(errors=errors,external=external,synthetic_blocked_inputs=3,synthetic_unit_suffix_conflict=True)
 assert not errors,errors;assert not external,external
 (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
