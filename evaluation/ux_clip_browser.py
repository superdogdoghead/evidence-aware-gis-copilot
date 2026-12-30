"""Public original ZIP preclip test without uploading large source to server."""
import argparse,hashlib,json,time
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def wait_clip(page, expected, timeout):
 from playwright.sync_api import expect
 try: expect(page.locator("#clipStatus")).to_contain_text(expected+" /",timeout=timeout)
 except Exception:
  print("Clip status",page.locator("#clipStatus").inner_text(),flush=True)
  raise
def main():
 a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("archive",type=Path);a.add_argument("fine",type=Path);a.add_argument("coarse",type=Path);a.add_argument("weight",type=Path);a.add_argument("chrome");p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=p.chrome,headless=True,args=["--no-sandbox","--no-proxy-server"]);c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True);page=c.new_page();errors=[];external=[];sizes=[];page.on("pageerror",lambda e:errors.append(str(e)));c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()));page.on("request",lambda r:sizes.append(len(r.post_data or "")) if r.method=="POST" else None);l=page.locator;page.goto(url+"/home");l('[data-task="guided-cross-scale"]').click();l("#lang").select_option("zh-CN");l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]");l("#clipBoundsPreset").click();l("#clipFile").set_input_files(p.archive.resolve());l("#clipMember").wait_for(state="visible");l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_100m-Gitter.csv");l("#clipConfirm").check();start=time.monotonic();l("#clipRun").click();wait_clip(page, "141", 120000);print("Fine crop elapsed",time.monotonic()-start,flush=True)
  l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible");l("#crossScalePanel").wait_for(state="visible");l("#csPreset").click();l("#csIndicator").fill("Vor1919");l("#csUnit").fill("buildings");l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis");l("#csClipOpen").click();l("#clipBoundsPreset").click();l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_1km-Gitter.csv");l("#clipConfirm").check();start=time.monotonic();l("#clipRun").click();wait_clip(page, "3", 120000);print("Coarse crop elapsed",time.monotonic()-start,flush=True)
  assert l("#csConnectedMode").is_checked();l("#csWeightFile").set_input_files(p.weight.resolve());page.get_by_text(p.weight.name,exact=True).first.wait_for();l("#csWeightUnit").fill("residential area density");l("#csWeightReference").fill("OSM mapped residential footprint");l("#csWeightConfirm").check();l("#csConfirm").check();l("#csRun").click();page.get_by_text("核对完成。",exact=True).wait_for(timeout=60000)
  with page.expect_download() as h:l("#csJSON").click()
  dest=out/"evidence.json";h.value.save_as(dest);r=json.loads(dest.read_text(encoding="utf-8"));assert r["totals"]["fine_published_total"]==330 and r["totals"]["official_coarse_total"]==376;assert r["fine_csv_bytes_sha256"]==hashlib.sha256(p.fine.read_bytes()).hexdigest();assert r["coarse_binding"]["csv_bytes_sha256"]==hashlib.sha256(p.coarse.read_bytes()).hexdigest()
  assert r["fine_preclip"]["archive_sha256"]==hashlib.sha256(p.archive.read_bytes()).hexdigest();assert r["coarse_binding"]["preclip"]["selected_records"]==3
  import zipfile
  with zipfile.ZipFile(p.archive) as z:
   for meta in [r["fine_preclip"],r["coarse_binding"]["preclip"]]:
    h=hashlib.sha256()
    with z.open(meta["member"]) as f:
     for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    assert h.hexdigest()==meta["source_sha256"]
  print("PASS exact official rows and original ZIP/member hashes",r["totals"],flush=True)
  ref=out/"public-roads.geojson"
  if ref.exists():
   l("#csReferenceLayer summary").click();l("#csRefFile").set_input_files(ref);page.get_by_text(ref.name,exact=False).wait_for();l("#csRefSource").fill("OpenStreetMap public map snapshot; visual only");l("#csMap").scroll_into_view_if_needed();page.screenshot(path=out/"reference.png")
   with page.expect_download() as h:l("#csJSON").click()
   dest2=out/"context-evidence.json";h.value.save_as(dest2);assert dest2.read_bytes()==dest.read_bytes()
   invalid=out/"wrong-crs.geojson";d=json.loads(ref.read_text());d["crs"]["properties"]["name"]="EPSG:4326";invalid.write_text(json.dumps(d));l("#csRefFile").set_input_files(invalid);page.get_by_text("Reference CRS differs",exact=False).wait_for();assert l("#csJSON").is_enabled()
  with page.expect_download() as h:l("#csProjectSave").click()
  h.value.save_as(out/"saved-project.json")
  assert l("#researchWorkflow").is_visible()
  assert l("#rwState1").get_attribute("data-state")=="done" and l("#rwState3").get_attribute("data-state")=="done"
  assert l("#rwState4").get_attribute("data-state")=="ready"
  l("#csBundle").scroll_into_view_if_needed();page.screenshot(path=out/"research-desktop.png")
  with page.expect_download() as h:l("#csBundle").click()
  archive=out/"research-bundle.zip";h.value.save_as(archive)
  with zipfile.ZipFile(archive) as z:
   assert z.testzip() is None
   m=json.loads(z.read("manifest.json"));assert not m["raw_inputs_included"]
   assert m["evidence_sha256"]==hashlib.sha256(dest.read_bytes()).hexdigest() and m["result_sha256"]==r["sha256"]
   assert m["inputs"]["fine"]["original_archive_or_csv_sha256"]==hashlib.sha256(p.archive.read_bytes()).hexdigest()
   assert m["inputs"]["coarse"]["original_archive_or_csv_sha256"]==hashlib.sha256(p.archive.read_bytes()).hexdigest()
   assert m["inputs"]["weight"]["original_geotiff_sha256"]==hashlib.sha256(p.weight.read_bytes()).hexdigest()
   assert set(z.namelist())==set(m["artifacts"])|{"manifest.json"}
   for path,info in m["artifacts"].items():
    raw=z.read(path);assert len(raw)==info["bytes"] and hashlib.sha256(raw).hexdigest()==info["sha256"]
   assert z.read("evidence/reconciliation.json")==dest.read_bytes()
   assert m["metrics"]==r["paired_import"]["full_metrics"]
   assert m["stages"][3]["step"]=="same_source_paired_validation"
   (out/"bundle-project.json").write_bytes(z.read("project.json"));assert json.loads(z.read("project.json"))["evidence"]==dest.read_text(encoding="utf-8")
  assert len(z.namelist())==10
  print("Research bundle: one download, 8 previous individual deliverables + manifest + readme; bytes",archive.stat().st_size,flush=True)
  page.set_viewport_size({"width":390,"height":844});l("#researchWorkflow").scroll_into_view_if_needed();page.screenshot(path=out/"research-mobile.png");assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
  l("#lang").select_option("en");assert "Research workflow" in l("#rwTitle").inner_text();l("#lang").select_option("zh-CN")
  l("#csWeightReference").fill("changed source declaration");assert l("#csBundle").is_disabled() and l("#csJSON").is_disabled();assert l("#rwState4").get_attribute("data-state")=="pending"

  page.set_viewport_size({"width":390,"height":844});assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1");page.screenshot(path=out/"mobile.png");assert not errors and not external and max(sizes)<32*1024*1024,(errors,external,sizes);print("Max loopback POST bytes",max(sizes),flush=True);b.close()
if __name__=="__main__":main()
