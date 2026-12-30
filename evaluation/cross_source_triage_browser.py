"""Actual P14 source-bound health -> polygon triage, independent cue oracle."""
import argparse,csv,hashlib,io,json,math,sqlite3,zipfile
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from pyproj import Transformer
from shapely.geometry import shape,box,mapping
from shapely.ops import transform
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def download(pg,selector,path):
 with pg.expect_download() as h:pg.locator(selector).click()
 h.value.save_as(path);return path.read_bytes()
def fixtures(out):
 # Independent fictional geometries, explicit UTM CRS. Two 1:1 differences,
 # one in tolerance, one missing attribute, weak accepted, N:N, rejected,
 # non-intersecting neighbors and boundary contact, all separated geographically.
 X,Y=500000,5500000
 def f(key,x,y,w,h,height,label):
  return {"type":"Feature","id":key,"geometry":mapping(box(X+x,Y+y,X+x+w,Y+y+h)),"properties":{"height_m":height,"class":label}}
 a=[f("P-within",0,0,10,10,10,"same"),f("P-exact",40,0,10,10,10,"A"),
    f("P-outside",80,0,10,10,10,"same"),f("P-missing",120,0,10,10,10,"same"),
    f("P-weak",160,0,20,20,10,"same"),f("P-complex-1",210,0,20,20,10,"same"),f("P-complex-2",220,0,20,20,10,"same"),
    f("P-rejected",270,0,10,10,10,"same"),f("P-near",310,0,10,10,10,"same"),f("P-boundary",350,0,10,10,10,"same"),
    f("P-only",390,0,10,10,10,"same")]
 b=[f("C-within",0,0,10,10,10.5,"same"),f("C-exact",40,0,10,10,10,"B"),
    f("C-outside",80,0,10,10,14,"same"),f("C-missing",120,0,10,10,None,"same"),
    f("C-weak",162,2,10,10,10,"same"),f("C-complex-1",214,0,20,20,10,"same"),f("C-complex-2",216,0,20,20,10,"same"),
    f("C-rejected",277,0,10,10,10,"same"),f("C-near",321,0,10,10,10,"same"),f("C-boundary",360,0,10,10,10,"same"),
    f("C-only",430,0,10,10,10,"same")]
 files=[]
 for name,features in (("fictional-primary.geojson",a),("fictional-comparison.geojson",b)):
  path=out/name;path.write_text(json.dumps({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:32632"}},"features":features}));files.append(path)
 return files
def oracle(files,result,attrs=False):
 # No matching.py, no triage module. Recompute all positive-area intersections
 # in the reported common projected CRS and graph components independently.
 docs=[json.loads(p.read_bytes()) for p in files]
 features=[d["features"] for d in docs]
 src=[d.get("crs",{}).get("properties",{}).get("name","OGC:CRS84") for d in docs]
 target=result["metadata"]["analysis_crs"];geo=[]
 for fs,crs in zip(features,src):
  t=Transformer.from_crs(crs,target,always_xy=True).transform
  geo.append([transform(t,shape(f["geometry"])) for f in fs])
 cfg=result["metadata"]["configuration"]["rule"];adj=defaultdict(set);weak=set();rejected=set();contact=set()
 for i,a in enumerate(geo[0],1):
  for j,b in enumerate(geo[1],1):
   if not a.intersects(b):continue
   area=a.intersection(b).area;ar=a.area;br=b.area
   if area==0:contact.update([(0,i),(1,j)]);continue
   iou=area/(ar+br-area);ra,rb=area/ar,area/br
   p,q=(0,i),(1,j)
   accept=area>=cfg["min_area_m2"] and (iou>=cfg["iou"] or(max(ra,rb)>=cfg["larger_fraction"]and min(ra,rb)>=cfg["smaller_fraction"]))
   if accept:
    adj[p].add(q);adj[q].add(p)
    if iou<.5:weak.update([p,q])
   else:rejected.update([p,q])
 allnodes={(side,i) for side,fs in enumerate(features) for i in range(1,len(fs)+1)}
 groups={};seen=set()
 for root in sorted(allnodes):
  if root in seen:continue
  group=set();todo=[root]
  while todo:
   n=todo.pop()
   if n in group:continue
   group.add(n);todo+=list(adj[n])
  seen|=group;p=[i for s,i in group if s==0];q=[i for s,i in group if s==1];flags=set()
  if not p:flags.add("triage_comparison")
  elif not q:flags.add("triage_primary")
  elif len(p)!=1 or len(q)!=1:flags.add("triage_complex")
  if group&rejected or (len(p)==len(q)==1 and group&weak):flags.add("triage_geometry")
  if attrs and len(p)==len(q)==1:
   pa=features[0][p[0]-1]["properties"];pb=features[1][q[0]-1]["properties"]
   if pa.get("height_m") is None or pb.get("height_m") is None:flags.add("triage_attribute_check")
   elif abs(pa["height_m"]-pb["height_m"])>1:flags.add("triage_difference")
   if pa.get("class")!=pb.get("class"):flags.add("triage_difference")
  groups[tuple(sorted(group))]=flags
 result_groups={}
 for c in result["cases"]:
  key=tuple(sorted((side,int(uid.rsplit(":",1)[1])) for side,slot in enumerate(["alkis","osm"]) for uid in c["members"][slot]))
  assert key in groups,("unmatched independent component",key)
  result_groups[c["id"]]=groups[key]
 assert len(result_groups)==len(groups)
 return result_groups
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","polygon","point","chrome"):a.add_argument(k,type=Path)
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 actual=[p.point.resolve()/"nyc-primary.geojson",p.polygon.resolve()/"osm-buildings.geojson"];synthetic=fixtures(out)
 errors=[];external=[];report={}
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  def context(url):
   c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True)
   c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
   c.on("dialog",lambda d:d.accept())
   return c
  def wait(pg):expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
  def opened(c,url,files):
   pg=c.new_page();pg.goto(url+"/");pg.get_by_role("link",name="Check your data first",exact=False).click()
   pg.locator("#sourceFiles").set_input_files(files);expect(pg.locator("#inventory .source-card")).to_have_count(2,timeout=60000);expect(pg.locator("#launchPolygon")).to_be_enabled()
   with c.expect_page() as h:pg.locator("#launchPolygon").click()
   child=h.value;expect(child.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
   child.locator("#checkSpatial").click();wait(child);expect(child.locator("#reviewOverview")).to_be_visible()
   return pg,child
  def setup_attributes(pg):
   l=pg.locator
   l("#focusMap").click()
   for field,cat in (("height_m",False),("class",True)):
    l("#add").click();row=l("#rows > details").last
    row.locator("select").nth(0).select_option(field);row.locator("select").nth(1).select_option(field)
    if cat:row.locator("select").nth(2).select_option("categorical")
    else:
     row.get_by_label("Primary unit",exact=True).fill("m");row.get_by_label("Other unit").fill("m");row.get_by_label("± primary unit").fill("1")
    row.locator("select").last.select_option("confirmed")
    row.get_by_text("Conditional comparison",exact=True).click()
    for box_,value in zip(row.locator("details").last.locator("input[type=text]").all(),["same fictional measurement","polygon","single observation","2026","same fictional protocol","illustrative"]):box_.fill(value)
    row.get_by_label("Meaningful zero").check();row.get_by_label("I declare").check()
    row.get_by_text("Conditional comparison",exact=True).click()
   l("#run").click();wait(pg)
   assert pg.evaluate("view.project.snapshot.result.summary.overall.comparable")>0
  def groups(pg):return pg.evaluate("Object.fromEntries([...currentTriage().byCase].map(([id,e])=>[id,[...e.groups].filter(g=>g!=='triage_all').sort()]))")
  def check(pg,files,attrs):
   r=pg.evaluate("view.project.snapshot.result");expected=oracle(files,r,attrs)
   got=groups(pg);assert {k:set(v) for k,v in got.items()}==expected
   for group in ["triage_all","triage_primary","triage_comparison","triage_complex","triage_geometry","triage_difference","triage_attribute_check"]:
    n=sum(bool(flags) if group=="triage_all" else group in flags for flags in expected.values());chip=pg.locator('[data-triage="'+group+'"]')
    assert int(chip.get_attribute("data-total"))==n,(group,n,chip.get_attribute("data-total"))
   return {g:sum(bool(v) if g=="triage_all" else g in v for v in expected.values()) for g in ["triage_all","triage_primary","triage_comparison","triage_complex","triage_geometry","triage_difference","triage_attribute_check"]}
  # Real NYC: identical snapshot plus all geometry groups, no invented attributes.
  c=context(base);_,old=opened(c,base,actual);old_sha=old.evaluate("view.project.snapshot.sha256")
  old.locator("#reviewOverview button").nth(2).click();clicks=1
  first=old.evaluate("selected");items=old.locator("#list button").all()
  if "0 primary" not in old.locator("#side .case-summary").inner_text():
   for item in items:
    if item.get_attribute("data-id")==first:continue
    item.click();clicks+=1
    if "0 primary" in old.locator("#side .case-summary").inner_text():break
  assert "0 primary" in old.locator("#side .case-summary").inner_text()
  c.close()
  c=context(new);_,pg=opened(c,new,actual);assert pg.evaluate("view.project.snapshot.sha256")==old_sha
  real=check(pg,actual,False);expect(pg.locator("#mapLocation")).not_to_contain_text("Locating",timeout=10000);pg.screenshot(path=out/"nyc-triage-en.png")
  pg.locator('[data-triage="triage_comparison"]').click();assert "0 primary" in pg.locator("#side .case-summary").inner_text()
  pg.locator("#deliver").click();pg.locator("#exportScope").select_option("all")
  download(pg,"#exportBundle",out/"nyc-all.zip");pg.screenshot(path=out/"nyc-qgis-delivery-en.png")
  report.update(nyc_snapshot=old_sha,nyc_groups=real,baseline_clicks_to_comparison_unpaired=clicks,new_clicks_to_comparison_unpaired=1)
  c.close()
  c=context(base);_,old=opened(c,base,synthetic);setup_attributes(old);old_sha=old.evaluate("view.project.snapshot.sha256");old_facts=old.evaluate("view.project.snapshot.result.facts")
  # Same task on a fixture with both primary-only and comparison-only records.
  old.locator("#reviewOverview button").nth(2).click();syn_unpaired_clicks=1
  first_old=old.evaluate("selected")
  if "0 primary" not in old.locator("#side .case-summary").inner_text():
   for item in old.locator("#list button").all():
    if item.get_attribute("data-id")==first_old:continue
    item.click();syn_unpaired_clicks+=1
    if "0 primary" in old.locator("#side .case-summary").inner_text():break
  assert "0 primary" in old.locator("#side .case-summary").inner_text()
  # Count actual baseline routine: filter to 1:1 and inspect each visible case until first outside tolerance.
  old.locator("#filterRelation").select_option("one_to_one");attr_clicks=1
  for item in old.locator("#list button").all():
   item.click();attr_clicks+=1
   if "Outside ±" in old.locator("#side").inner_text():break
  assert "Outside ±" in old.locator("#side").inner_text()
  c.close()
  c=context(new);owner,pg=opened(c,new,synthetic);setup_attributes(pg)
  assert pg.evaluate("view.project.snapshot.sha256")==old_sha
  assert pg.evaluate("view.project.snapshot.result.facts")==old_facts
  syn=check(pg,synthetic,True);assert syn["triage_complex"]==1 and syn["triage_difference"]==2 and syn["triage_attribute_check"]==1
  pg.screenshot(path=out/"synthetic-triage-en.png")
  pg.locator('[data-triage="triage_comparison"]').click()
  assert "0 primary" in pg.locator("#side .case-summary").inner_text()
  # Compare exactly the same task as the baseline: first case outside tolerance,
  # not merely opening the broader attribute-attention group.
  pg.locator('[data-triage="triage_difference"]').click();new_attr_clicks=1
  if "Outside ±" not in pg.locator("#side").inner_text():
   pg.locator("#triageNext").click();new_attr_clicks+=1
  assert "Outside ±" in pg.locator("#side").inner_text()
  expect(pg.locator("#jumpAttributeEvidence")).to_be_visible()
  pg.locator("#jumpAttributeEvidence").click();expect(pg.locator("#attributeFacts")).to_be_focused()
  first=pg.evaluate("selected");pending=int(pg.locator("#triageProgress").get_attribute("data-pending"))
  pg.locator("#side select").select_option("Needs investigation");pg.locator("#side textarea").fill("P14 fictional only: verify source meaning and tolerance.")
  assert int(pg.locator("#triageProgress").get_attribute("data-pending"))==pending and pg.locator("#triageProgress").get_attribute("data-investigation")=="1"
  pg.locator("#side select").select_option("Review completed")
  assert int(pg.locator("#triageProgress").get_attribute("data-pending"))==pending-1
  pg.locator("#triageNext").click();assert pg.evaluate("selected")!=first
  pg.locator("#language").select_option("zh-CN");pg.screenshot(path=out/"synthetic-triage-zh.png")
  pg.set_viewport_size({"width":390,"height":844});assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1");pg.screenshot(path=out/"triage-mobile-zh.png",full_page=True)
  pg.set_viewport_size({"width":1440,"height":920});pg.locator("#language").select_option("en")
  pg.locator("#deliver").click();pg.locator("#exportScope").select_option("filtered")
  raw=download(pg,"#exportBundle",out/"triage-filtered.zip")
  pg.locator("#exportScope").select_option("all");download(pg,"#exportBundle",out/"triage-all.zip");pg.locator("#exportScope").select_option("filtered")
  pg.locator("#language").select_option("zh-CN");pg.screenshot(path=out/"synthetic-qgis-delivery-zh.png")
  pg.set_viewport_size({"width":390,"height":844});assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1");pg.locator("#exportBundle").scroll_into_view_if_needed();pg.screenshot(path=out/"qgis-delivery-mobile-zh.png")
  pg.set_viewport_size({"width":1440,"height":920});pg.locator("#language").select_option("en")
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   manifest=json.loads(z.read("manifest.json"));proj=json.loads(z.read("project.json"));assert proj["snapshot"]["sha256"]==old_sha
   assert manifest["gis_counts"]["cases"]==2 and len(proj["snapshot"]["result"]["cases"])>2
   assert proj["reviews"][first]["state"]=="Review completed"
   assert all(sha(z.read(n))==m["sha256"] for n,m in manifest["files"].items())
   gpkg=out/"triage-filtered.gpkg";gpkg.write_bytes(z.read("gis/review-layers.gpkg"))
   with sqlite3.connect(gpkg) as db:
    a={r[0] for r in db.execute("SELECT feature_uid FROM primary_review")};bids={r[0] for r in db.execute("SELECT feature_uid FROM comparison_review")}
    assert all(x in a and y in bids for x,y in db.execute("SELECT primary_feature_uid,comparison_feature_uid FROM candidate_pairs"))
  # Same-source changed threshold creates new snapshot with no transferred notes;
  # back to exact prior configuration recovers archived note. Filter is presentation.
  pg.locator("#compare").click()
  if pg.locator("#settings").is_hidden():pg.locator("#focusMap").click()
  if pg.locator("#iou").is_hidden():pg.locator("#settings > details > summary").click()
  pg.locator("#iou").fill("0.8");pg.locator("#run").click();wait(pg)
  assert pg.evaluate("view.project.snapshot.sha256")!=old_sha and not pg.evaluate("Object.keys(view.project.reviews).length")
  if pg.locator("#settings").is_hidden():pg.locator("#focusMap").click()
  if pg.locator("#iou").is_hidden():pg.locator("#settings > details > summary").click()
  pg.locator("#iou").fill("0.5");pg.locator("#run").click()
  if pg.locator("#unsavedDialog").is_visible():pg.locator("#unsavedContinue").click()
  wait(pg)
  assert pg.evaluate("view.project.snapshot.sha256")==old_sha and pg.evaluate("view.project.reviews")[first]["state"]=="Review completed"
  report.update(synthetic_snapshot=old_sha,synthetic_groups=syn,baseline_controls_to_first_outside_tolerance=attr_clicks,new_controls_to_first_outside_tolerance=new_attr_clicks,synthetic_baseline_clicks_to_comparison_unpaired=syn_unpaired_clicks,synthetic_new_clicks_to_comparison_unpaired=1,filtered_cases=2,note_restored_after_rule_roundtrip=True)
  c.close();b.close()
 report.update(errors=errors,external=external);assert not errors,errors;assert not external,external
 (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
