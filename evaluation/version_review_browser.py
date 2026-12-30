"""Actual P16 UI, real NYC public source baseline + deliberately edited version.
Independent Shapely oracle derives stable-member groups and incident relations.
"""
import argparse,copy,hashlib,json,math,zipfile
from collections import defaultdict,Counter
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from shapely.geometry import shape,box,mapping
from shapely.affinity import translate
from shapely.ops import transform
from pyproj import Transformer
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
FIELDS=("OBJECTID","osm_way")
def read(p):return json.loads(p.read_bytes())
def make_versions(out,files):
 docs=list(map(read,files));a,b=[x["features"] for x in docs]
 g1=[shape(f["geometry"]) for f in a];g2=[shape(f["geometry"]) for f in b]
 union_bounds=[min(g.bounds[0] for g in g1+g2),min(g.bounds[1] for g in g1+g2),max(g.bounds[2] for g in g1+g2),max(g.bounds[3] for g in g1+g2)]
 extent=box(*union_bounds)
 def interior(g):return extent.contains(g) and all(abs(x-y)>1e-8 for x,y in zip(g.bounds,union_bounds))
 delete=next(i for i,g in enumerate(g2) if interior(g) and not any(g.intersects(h) for h in g1))
 move=next(i for i,g in enumerate(g1) if interior(g) and sum(g.intersects(h) for h in g2)==1 and extent.contains(translate(g,xoff=0.000002)))
 x0,y0,x1,y1=union_bounds
 spot=next(q for i in range(1,20) for j in range(1,20) if not any((q:=box(x0+(x1-x0)*i/20,y0+(y1-y0)*j/20,x0+(x1-x0)*i/20+.00002,y0+(y1-y0)*j/20+.00002)).intersects(g) for g in g1+g2))
 # Avoid changing global bounding extent, only internal geometry/records.
 edits=copy.deepcopy(docs)
 edits[0]["features"][move]["geometry"]=mapping(translate(g1[move],xoff=.000002))
 removed=edits[1]["features"].pop(delete)["properties"]["osm_way"]
 edits[1]["features"].append({"type":"Feature","id":"controlled-add","properties":{"osm_way":"fictional-added-record"},"geometry":mapping(spot)})
 for d in edits:d["features"].reverse()
 folder=out/"modified";folder.mkdir()
 paths=[]
 for doc,original in zip(edits,files):
  p=folder/original.name;p.write_text(json.dumps(doc));paths.append(p)
 return paths,dict(moved=a[move]["properties"]["OBJECTID"],removed=removed,added="fictional-added-record")

def graph(files,result,fields=FIELDS):
 docs=[read(p) for p in files];geoms={};keys={}
 for side,(d,field) in enumerate(zip(docs,fields)):
  crs=d.get("crs",{}).get("properties",{}).get("name","OGC:CRS84")
  proj=Transformer.from_crs(crs,result["metadata"]["analysis_crs"],always_xy=True).transform
  for i,f in enumerate(d["features"],1):
   val=f["properties"][field];key=(side,str(val));keys[(side,i)]=key
   native=shape(f["geometry"]);geoms[key]=(native,transform(proj,native))
 rules=result["metadata"]["configuration"]["rule"];adj=defaultdict(set);edges=defaultdict(list)
 for (side,a),(na,g) in geoms.items():
  if side:continue
  for (side2,b),(nb,h) in geoms.items():
   if not side2 or not g.intersects(h):continue
   area=g.intersection(h).area;ga,ha=g.area,h.area;iou=area/(ga+ha-area)
   ra,rb=area/ga,area/ha
   accepted=area>=rules["min_area_m2"] and (iou>=rules["iou"] or (max(ra,rb)>=rules["larger_fraction"] and min(ra,rb)>=rules["smaller_fraction"]))
   e=(a,b,accepted,area,ga,ha)
   edges[(0,a)].append(e);edges[(1,b)].append(e)
   if accepted:adj[(0,a)].add((1,b));adj[(1,b)].add((0,a))
 groups={};done=set()
 for key in geoms:
  if key in done:continue
  stack=[key];group=set()
  while stack:
   k=stack.pop()
   if k in group:continue
   group.add(k);stack.extend(adj[k])
  done|=group;groups[frozenset(group)]=None
 # Actual membership must match independent graph (not merely counts).
 bycase={}
 for c in result["cases"]:
  group=frozenset(keys[(side,int(k.rsplit(":",1)[1]))] for side,slot in enumerate(("alkis","osm")) for k in c["members"][slot])
  assert group in groups;bycase[c["id"]]=group
 assert len(groups)==len(bycase)
 def incident(group):return sorted({e for k in group for e in edges[k]})
 return bycase,geoms,incident
def oracle(oldfiles,newfiles,old,new,fields=FIELDS):
 oc,og,oe=graph(oldfiles,old,fields);nc,ng,ne=graph(newfiles,new,fields)
 old_groups={g:k for k,g in oc.items()};statuses={};used=set()
 for cid,group in nc.items():
  prev={k for k,g in oc.items() if group&g};used|=prev
  if group in old_groups:
   old_edges=oe(group);new_edges=ne(group)
   same_edges=len(old_edges)==len(new_edges) and all(a[:3]==b[:3] and all(math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-8) for x,y in zip(a[3:],b[3:])) for a,b in zip(old_edges,new_edges))
   statuses[cid]="unchanged" if same_edges and all(og[k][0].equals_exact(ng[k][0],0) for k in group) else "changed"
  elif prev:statuses[cid]="incomparable"
  else:statuses[cid]="new"
 return statuses,{k:"disappeared" for k in oc if k not in used}
def main():
 ap=argparse.ArgumentParser()
 for k in ("out","polygon","point","chrome"):ap.add_argument(k,type=Path)
 p=ap.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 orig=[p.point.resolve()/"nyc-primary.geojson",p.polygon.resolve()/"osm-buildings.geojson"]
 new,edits=make_versions(out,orig);errors=[];external=[]
 with serve(ROOT,out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True)
  c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
  c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
  c.on("dialog",lambda d:d.accept())
  def open_(files):
   owner=c.new_page();owner.goto(url+"/");owner.get_by_role("link",name="Check your data first",exact=False).click()
   owner.locator("#sourceFiles").set_input_files(files);expect(owner.locator("#launchPolygon")).to_be_enabled(timeout=60000)
   with c.expect_page() as h:owner.locator("#launchPolygon").click()
   pg=h.value;expect(pg.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
   pg.locator("#checkSpatial").click();expect(pg.locator("#reviewOverview")).to_be_visible(timeout=60000)
   expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
   return owner,pg
  def download(pg,selector,name):
   with pg.expect_download() as h:pg.locator(selector).click()
   path=out/name;h.value.save_as(path);return path
  def import_old(pg,project,files,expected=None,fields=FIELDS):
   pg.locator("#versionDetails").evaluate("(d)=>d.open=true")
   pg.locator("#versionProject").set_input_files(project);pg.locator("#versionPrimary").set_input_files(files[0]);pg.locator("#versionComparison").set_input_files(files[1])
   pg.locator("#versionPrimaryId").fill(fields[0]);pg.locator("#versionComparisonId").fill(fields[1]);pg.locator("#versionDeclare").check()
   if expected:pg.locator("#versionReopen").set_input_files(expected)
   pg.locator("#versionRun").click();expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
  old_owner,old=open_(orig);old_result=old.evaluate("view.project.snapshot.result");old_sha=old.evaluate("view.project.snapshot.sha256")
  # Choose previous stable moved record; note only belongs to old snapshot.
  oi=next(i+1 for i,f in enumerate(read(orig[0])["features"]) if f["properties"]["OBJECTID"]==edits["moved"])
  oc=next(ca["id"] for ca in old_result["cases"] if any(k.endswith(":"+str(oi)) for k in ca["members"]["alkis"]))
  old.locator(f'#list button[data-id="{oc}"]').click()
  old.locator("#side select").select_option("Review completed");old.locator("#side textarea").fill("Previous NYC controlled test only")
  old.locator("#deliver").click();project=download(old,"#save","previous.json")
  new_owner,pg=open_(new);current=pg.evaluate("view.project.snapshot.result");new_sha=pg.evaluate("view.project.snapshot.sha256")
  assert old_sha!=new_sha and not pg.evaluate("Object.keys(view.project.reviews).length")
  expected,old_only=oracle(orig,new,old_result,current)
  import_old(pg,project,orig)
  expect(pg.locator("#versionResults")).to_be_visible(timeout=30000)
  report=pg.evaluate("versionReport")
  assert {r["current_case"]:r["status"] for r in report["rows"] if r["current_case"] is not None}==expected
  assert {r["previous_cases"][0]:r["status"] for r in report["rows"] if r["current_case"] is None}==old_only
  assert set(report["current_counts"])=={"new","changed","unchanged","incomparable"}
  assert report["current_counts"]["new"]==1 and report["previous_only_counts"]["disappeared"]==1 and report["current_counts"]["changed"]>=1
  assert any("Previous NYC controlled test only" in [n["note"] for n in r["previous_reviews"]] for r in report["rows"])
  assert not pg.evaluate("Object.keys(view.project.reviews).length")
  pg.screenshot(path=out/"version-review-nyc-en.png")
  assert int(pg.locator("#count").inner_text().split()[0])==sum(v for k,v in report["current_counts"].items() if k!="unchanged")
  saved=download(pg,"#versionDownload","version-report.json")
  # Filtered P15 native ZIP still exact current snapshot, not previous notes.
  pg.locator("#deliver").click();pg.locator("#exportScope").select_option("filtered")
  z=download(pg,"#exportBundle","current-review.zip")
  with zipfile.ZipFile(z) as f:
   m=json.loads(f.read("manifest.json"));pr=json.loads(f.read("project.json"))
   assert m["gis_counts"]["cases"]==sum(v for k,v in report["current_counts"].items() if k!="unchanged")
   assert pr["snapshot"]["sha256"]==new_sha and not pr["reviews"]
  pg.locator("#compare").click()
  # Same name, wrong bytes rejected; previous tab still saveable.
  import_old(pg,project,new)
  expect(pg.locator("#message")).to_contain_text("Previous source mismatch")
  expect(pg.locator("#versionResults")).to_be_hidden()
  assert old.evaluate("view.project.reviews")[oc]["note"]=="Previous NYC controlled test only"
  old.locator("#deliver").click();download(old,"#save","previous-repeat.json")
  assert project.read_bytes()==(out/"previous-repeat.json").read_bytes()
  # Restore from real saved report after re-open in truly independent tab.
  new2_owner,new2=open_(new);assert new2.evaluate("view.project.snapshot.sha256")==new_sha
  import_old(new2,project,orig,saved);expect(new2.locator("#versionResults")).to_be_visible()
  assert new2.evaluate("versionReport.sha256")==report["sha256"]
  new2.locator("#language").select_option("zh-CN");new2.screenshot(path=out/"version-review-nyc-zh.png")
  new2.set_viewport_size({"width":390,"height":844});assert new2.evaluate("document.documentElement.scrollWidth<=innerWidth+1");new2.locator("#versionResults").scroll_into_view_if_needed();new2.screenshot(path=out/"version-review-mobile-zh.png")
  new2.set_viewport_size({"width":1440,"height":920});new2.locator("#language").select_option("en")
  # Configuration change disables previous report; recompute, same source
  # fingerprint but changed threshold -> strictly blocked.
  new2.locator("#focusMap").click()
  if new2.locator("#iou").is_hidden():new2.locator("#settings > details > summary").click()
  new2.locator("#iou").fill("0.8");new2.locator("#run").click();expect(new2.locator("body:not([inert])")).to_be_visible(timeout=60000)
  expect(new2.locator("#versionResults")).to_be_hidden()
  import_old(new2,project,orig)
  expect(new2.locator("#message")).to_contain_text("Incompatible configuration")
  assert not new2.evaluate("Object.keys(view.project.reviews).length")
  # Independent fictional split/merge fixture through actual GUI. The unit
  # fixture provides only source files; independent Shapely oracle derives groups.
  import sys
  sys.path.insert(0,str(ROOT/"tests"))
  from test_version_review import setup
  syn=out/"fictional";syn.mkdir();setup(syn)
  synold=[syn/"old-a.geojson",syn/"old-b.geojson"];synnew=[syn/"new-a.geojson",syn/"new-b.geojson"]
  for f in (synold[1],synnew[1]):
   doc=read(f)
   for feature in doc["features"]:feature["properties"]["source_role"]="fictional-comparison"
   f.write_text(json.dumps(doc))
  c.close();c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True);c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()));c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
  so,sop=open_(synold);sold=sop.evaluate("view.project.snapshot.result");sop.locator("#deliver").click()
  sph=download(sop,"#save","fictional-before.json")
  c.close();c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True);c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()));c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
  sn,snp=open_(synnew);scur=snp.evaluate("view.project.snapshot.result")
  se,sd=oracle(synold,synnew,sold,scur,("rid","rid"))
  import_old(snp,sph,synold,fields=("rid","rid"));expect(snp.locator("#versionResults")).to_be_visible(timeout=30000)
  sr=snp.evaluate("versionReport");assert {r["current_case"]:r["status"] for r in sr["rows"] if r["current_case"] is not None}==se
  assert {r["previous_cases"][0]:r["status"] for r in sr["rows"] if r["current_case"] is None}==sd
  assert sr["current_counts"]=={"new":1,"changed":1,"unchanged":3,"incomparable":1}
  snp.locator('[data-version="incomparable"]').click();snp.screenshot(path=out/"version-review-fictional-split.png")
  c.close();b.close()
 assert not errors,errors;assert not external,external
 summary=dict(old_sha=old_sha,current_sha=new_sha,version_sha=report["sha256"],changes=edits,counts=report["current_counts"],previous_only=report["previous_only_counts"],old_cases=len(old_result["cases"]),new_cases=len(current["cases"]),new_review_queue=sum(v for k,v in report["current_counts"].items() if k!="unchanged"),previous_note_read_only=True,wrong_source_rejected=True,config_rejected=True,restore_verified=True,fictional_counts=sr["current_counts"],fictional_previous_only=sr["previous_only_counts"],external=external,errors=errors)
 (out/"report.json").write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
