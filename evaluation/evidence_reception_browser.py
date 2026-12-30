"""Receive real, previously generated files in actual Chromium; independent stdlib oracle.
No protected/private sources or adversarial archive extraction.
"""
import argparse,hashlib,io,json,stat,struct,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def members(raw,recursive=True):
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  m=json.loads(z.read("manifest.json"));table=m.get("files",m.get("artifacts"))
  assert set(z.namelist())==set(table)|{"manifest.json"}
  for k,v in table.items():
   r=z.read(k);assert len(r)==v["bytes"] and sha(r)==v["sha256"]
  n=len(table)
  if recursive:
   for name in table:
    if name.startswith("parents/") and name.endswith(".zip"):n+=members(z.read(name))
  return n
def unpack(raw):
 with zipfile.ZipFile(io.BytesIO(raw)) as z:return {k:z.read(k) for k in z.namelist()}
def repack(files):
 b=io.BytesIO()
 with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
  for k,v in files.items():z.writestr(k,v)
 return b.getvalue()
def rehash(files,key):
 m=json.loads(files["manifest.json"]);table=m.get("files",m.get("artifacts"));table[key]={"bytes":len(files[key]),"sha256":sha(files[key])}
 files["manifest.json"]=json.dumps(m).encode()
 return files
def main():
 ap=argparse.ArgumentParser()
 for k in ("out","polygon_zip","version_zip","version_json","chain_zip","point_manifest","polygon_inputs","point_inputs","chrome"):ap.add_argument(k,type=Path)
 ap.add_argument("--teaching",type=Path)
 p=ap.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 polygon=p.polygon_zip.resolve();version=p.version_zip.resolve();chain=p.chain_zip.resolve();point_manifest=p.point_manifest.resolve()
 cp=unpack(chain.read_bytes());ctrl=out/"controlled-parent.zip";ctrl.write_bytes(cp["parents/A.zip"])
 point=json.loads(point_manifest.read_bytes());chain_obj=json.loads(cp["chain.json"])
 original=[p.point_inputs.resolve()/"nyc-primary.geojson",p.polygon_inputs.resolve()/"osm-buildings.geojson"]
 pts=p.point_inputs.resolve()/"osm-tagged-points.geojson"
 probes=[]
 def bad(name,raw,expectation):
  f=out/name;f.write_bytes(raw);probes.append((f,expectation))
 x=unpack(polygon.read_bytes());x["report.md"]+=b"\nmodified";bad("bad-hash.zip",repack(x),"hash mismatch")
 x=unpack(polygon.read_bytes());del x["gis/candidate-pairs.csv"];bad("missing.zip",repack(x),"Missing or unexpected")
 x=unpack(polygon.read_bytes());x["project.json"]=unpack(version.read_bytes())["project.json"];bad("mixed-project.zip",repack(rehash(x,"project.json")),"project and evidence disagree")
 x=unpack(polygon.read_bytes());m=json.loads(x["manifest.json"]);m["schema"]="polygon-review-bundle/99";x["manifest.json"]=json.dumps(m).encode();bad("unknown-version.zip",repack(x),"Unsupported ZIP")
 x=unpack(polygon.read_bytes());x["../escape.txt"]=b"do not extract";bad("traversal.zip",repack(x),"Unsafe")
 x=bytearray(polygon.read_bytes());cd=x.index(b"PK\x01\x02");struct.pack_into("<I",x,cd+24,129*1024*1024);bad("oversize.zip",bytes(x),"Uncompressed")
 x=unpack(chain.read_bytes());x["parents/B.zip"]=x["parents/A.zip"];bad("mixed-parent.zip",repack(rehash(x,"parents/B.zip")),"Chain parent fingerprint")
 x=unpack(chain.read_bytes());inner=unpack(x["parents/A.zip"]);inner["derived/targets.geojson"]+=b" ";x["parents/A.zip"]=repack(rehash(inner,"derived/targets.geojson"));bad("nested-tamper.zip",repack(rehash(x,"parents/A.zip")),"Controlled artifact binding")
 x=json.loads(point_manifest.read_bytes());x["runs"][0]["result_sha256"]="0"*64;x["sha256"]=sha(json.dumps({k:v for k,v in x.items() if k!="sha256"},ensure_ascii=False,sort_keys=True,separators=(",",":")).encode());bad("rebound-fake.json",json.dumps(x).encode(),"Experiment disagrees")
 bad("duplicate.json",b'{"schema":"gis-workbench/1","schema":"other"}',"Duplicate JSON member")
 errors=[];external=[];report=[]
 with serve(ROOT,out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  c=b.new_context(viewport={"width":1440,"height":920},accept_downloads=True)
  c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
  c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
  c.on("dialog",lambda d:d.accept())
  pg=c.new_page();pg.goto(url+"/");pg.get_by_role("link",name="Check received evidence",exact=False).click()
  expect(pg.locator("h1")).to_contain_text("Check received evidence")
  def verify(file,schema,identity,expected_n=0):
   pg.locator("#file").set_input_files(file);pg.locator("#check").click()
   expect(pg.locator("#results")).to_be_visible(timeout=60000)
   r=pg.evaluate("outcome")
   assert r["schema"]==schema and r["identity_sha256"]==identity and r["verified_members"]==expected_n
   assert not r["originals_replayed"] and not r["authenticity_verified"] and r["received_bytes_sha256"]==sha(file.read_bytes())
   report.append({"schema":schema,"identity_sha256":identity,"members":expected_n})
   return r
  m=json.loads(unpack(polygon.read_bytes())["manifest.json"])
  r=verify(polygon,"polygon-review-bundle/1",m["snapshot_sha256"],members(polygon.read_bytes()))
  assert {x["sha256"] for x in r["originals"]}=={sha(f.read_bytes()) for f in original}
  pg.screenshot(path=out/"receive-nyc-en.png");expect(pg.locator("#open")).to_have_attribute("href","/generic")
  m=json.loads(unpack(version.read_bytes())["manifest.json"])
  r=verify(version,"polygon-review-bundle/1",m["snapshot_sha256"],members(version.read_bytes()));assert r["summary"]["all_cases"]==57 and r["summary"]["gis_cases"]==2
  v=json.loads(p.version_json.read_bytes());r=verify(p.version_json.resolve(),"polygon-version-review/1",v["sha256"]);assert r["summary"]=={"current_cases":57,"previous_only":1}
  cm=json.loads(unpack(ctrl.read_bytes())["manifest.json"]);verify(ctrl,"research-workflow-bundle/1",cm["result_sha256"],members(ctrl.read_bytes()))
  r=verify(chain,"research-chain-archive/1",chain_obj["sha256"],members(chain.read_bytes()))
  assert r["summary"]["expected"]==300 and r["summary"]["published"]==141 and r["summary"]["sensitivity"] is True
  expect(pg.locator("#meaning")).to_contain_text("not independent ground truth")
  pg.locator("#sources").evaluate("(d)=>d.open=true");pg.screenshot(path=out/"receive-chain-en.png")
  pg.locator("#lang").select_option("zh-CN");pg.screenshot(path=out/"receive-chain-zh.png")
  pg.set_viewport_size({"width":390,"height":844});assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1");pg.screenshot(path=out/"receive-chain-mobile.png")
  pg.set_viewport_size({"width":1440,"height":920});pg.locator("#lang").select_option("en")
  for file,expectation in probes:
   pg.locator("#file").set_input_files(file);pg.locator("#check").click()
   expect(pg.locator("#status")).to_contain_text(expectation,timeout=60000);expect(pg.locator("#results")).to_be_hidden()
  pg.screenshot(path=out/"receive-rejected.png")
  pg.locator("#lang").select_option("zh-CN");expect(pg.locator("#status")).to_contain_text("检查中止");pg.screenshot(path=out/"receive-rejected-zh.png");pg.locator("#lang").select_option("en")
  if p.teaching:
   teaching=p.teaching.resolve();tc=json.loads(unpack(teaching.read_bytes())["chain.json"]);rr=verify(teaching,"research-chain-archive/1",tc["sha256"],members(teaching.read_bytes()));assert rr["summary"]["expected"]==200 and rr["summary"]["published"]==6
   expect(pg.locator("#reference")).to_contain_text(tc["support"]["agreement"]["reference"]);assert rr["meaning"]=="same_source"
  # Receiving checker does not execute or rebind. Follow its link explicitly
  # and perform the existing exact-source workbench replay.
  r=verify(point_manifest,"gis-workbench/1",point["sha256"]);assert r["summary"]["runs"]==2 and r["summary"]["replayable_point_runs"]==2
  assert {x["sha256"] for x in r["originals"]}=={sha(pts.read_bytes()),sha(original[0].read_bytes())}
  pg.screenshot(path=out/"receive-point-en.png")
  pg.locator("#open").click();expect(pg.locator("#openManifest")).to_be_visible()
  pg.locator("#openManifest").set_input_files(point_manifest);expect(pg.locator("#runs .run-row")).to_have_count(2)
  expect(pg.locator("[data-replay]").first).to_be_disabled()
  pg.locator("#sourceFiles").set_input_files([pts,original[0]]);expect(pg.locator("[data-replay]").first).to_be_enabled(timeout=60000)
  with c.expect_page() as h:pg.locator("[data-replay]").first.click()
  child=h.value;expect(child.locator("#projectLinkStatus")).to_contain_text("Recomputed result matches",timeout=60000)
  assert child.evaluate("result.sha256")==point["runs"][0]["result_sha256"]
  assert child.locator("#detail textarea").input_value()==point["runs"][0]["experiment"]["review_project"]["review_notes"]["point-000001"]
  pg.screenshot(path=out/"receive-point-replayed.png")
  # Follow checker to normal polygon rebind using exact originals.
  poly=c.new_page();poly.goto(url+"/evidence-check");pg=poly
  m=json.loads(unpack(polygon.read_bytes())["manifest.json"]);verify(polygon,"polygon-review-bundle/1",m["snapshot_sha256"],members(polygon.read_bytes()))
  project_file=out/"received-project.json";project_file.write_bytes(unpack(polygon.read_bytes())["project.json"])
  pg.locator("#open").click();expect(pg.locator("#uploads input[type=file]").first).to_be_visible()
  pg.locator("#project").set_input_files(project_file);expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
  pg.locator("#import").click()
  for i,file in enumerate(original):
   pg.locator("#uploads input[type=file]").nth(i).set_input_files(file);expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
   card=pg.locator("#uploads .card").nth(i);card.get_by_role("button",name="Open layer").click();expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
  pg.locator("#rebind").click();expect(pg.locator("body:not([inert])")).to_be_visible(timeout=60000)
  assert pg.evaluate("view.project.snapshot.sha256")==m["snapshot_sha256"] and not pg.evaluate("stale")
  pg.locator("#deliver").click()
  with pg.expect_download() as h:pg.locator("#save").click()
  restored=out/"received-reopened-project.json";h.value.save_as(restored)
  assert json.loads(restored.read_bytes())==json.loads(project_file.read_bytes())
  c.close();b.close()
 assert not errors and not external,(errors,external)
 summary=dict(valid=report,rejected=[f.name for f,_ in probes],point_replayed=point["runs"][0]["result_sha256"],polygon_rebound=m["snapshot_sha256"],errors=errors,external=external)
 (out/"report.json").write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
