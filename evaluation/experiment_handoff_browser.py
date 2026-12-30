"""Actual browser handoff: two NYC runs, separate notes and fresh reviewer.
Compare P9's existing strongest individual review project reopen to P10's one file.
"""
import argparse,hashlib,json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(v):return hashlib.sha256(v).hexdigest()
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","polygon","point","chrome"):a.add_argument(k,type=Path)
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 primary=p.polygon/"nyc-primary.geojson";points=p.point/"osm-tagged-points.geojson"
 refs=[sha(f.read_bytes()) for f in (points,primary)]
 errors=[];external=[];notes=["0 m: no candidate does not prove absence.","25 m: nearby candidate requires verification."]
 def ctx(browser,url):
  c=browser.new_context(viewport={"width":1280,"height":920},accept_downloads=True)
  def route(r):
   if r.request.url.startswith(url+"/"):r.continue_()
   else:external.append(r.request.url);r.abort()
  c.route("**/*",route)
  def start(pg):pg.on("pageerror",lambda e:errors.append(str(e)));pg.set_default_timeout(12000)
  c.on("page",start);c.on("dialog",lambda d:d.accept())
  return c
 def download(pg,selector,name):
  with pg.expect_download() as h:pg.locator(selector).click()
  dest=out/name;h.value.save_as(dest);return dest
 def select_first_unmatched(pg):
  # Same point in both runs: intentionally choose stable key where relation changes.
  pg.locator("#filter").select_option("all")
  pg.locator('[data-point-key="point-000001"]').click()
 def enter_note(pg,note):
  select_first_unmatched(pg);pg.locator("#detail textarea").fill(note)
 def record_standalone(pg,url,radius,note,i):
  pg.goto(url+"/point-review?guided=1");pg.locator("#guidedFiles").set_input_files([points,primary]);pg.locator("#guidedCards").wait_for()
  pg.locator("#semantics").select_option("representative")
  if radius:pg.locator("#guidedAdvanced summary").click();pg.locator("#radius").fill(str(radius))
  pg.locator("#analyze").click();pg.locator("#results").wait_for()
  enter_note(pg,note)
  evidence=download(pg,"#jsonExport",f"p9-evidence-{i}.json")
  project=download(pg,"#projectSave",f"p9-project-{i}.json")
  return evidence,project
 def baseline_reopen(pg,url,project,evidence,note):
  pg.goto(url+"/point-review")
  pg.locator("#projectTools summary").click();pg.locator("#projectFile").set_input_files(project)
  expect(pg.locator("#verifyProject")).to_be_disabled()
  pg.locator("#points").set_input_files(points);pg.locator("#polygons").set_input_files(primary)
  pg.locator("#verifyProject").click();pg.locator("#results").wait_for()
  assert pg.evaluate("result.sha256")==json.loads(evidence.read_bytes())["result"]["sha256"]
  assert pg.locator("#detail textarea").input_value()==note
  # Exact existing P9 review project reopen is a fair baseline; it is not merely manual execution.
  pg.locator("#results").scroll_into_view_if_needed()
 def child(c,pg,selector):
  with c.expect_page() as popup:pg.locator(selector).click()
  pp=popup.value;pp.wait_for_load_state("domcontentloaded");return pp
 def snapshot_before(pg):
  pg.locator(".p-runs").scroll_into_view_if_needed();pg.screenshot(path=out/"p9-recorded-fingerprints.png")
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-proxy-server","--disable-background-networking"])
  old=ctx(b,base);baseline=[]
  for i,r in enumerate((0,25),1):
   pg=old.new_page();baseline.append(record_standalone(pg,base,r,notes[i-1],i))
  old.close();review=ctx(b,base)
  for i,(ev,pr) in enumerate(baseline,1):
   baseline_reopen(review.new_page(),base,pr,ev,notes[i-1])
  review.close()
  # P9 project reference interface: records both results, but contains no editable params or notes.
  p9=ctx(b,base);pg=p9.new_page();pg.goto(base+"/project")
  pg.locator("#sourceFiles").set_input_files([points,primary]);expect(pg.locator("#launchPoint")).to_be_enabled(timeout=60000)
  for radius in (0,25):
   pp=child(p9,pg,"#launchPoint");expect(pp.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
   pp.locator("#semantics").select_option("representative")
   if radius:pp.locator("#guidedAdvanced summary").click();pp.locator("#radius").fill(str(radius))
   pp.locator("#analyze").click();pp.locator("#results").wait_for();pp.locator("#recordProjectRun").click()
   expect(pp.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=30000)
  snapshot_before(pg);old_manifest=json.loads(download(pg,"#saveManifest","p9-fingerprints.json").read_bytes());assert all("experiment" not in r for r in old_manifest["runs"]);p9.close()
  author=ctx(b,new);pg=author.new_page();pg.goto(new+"/project")
  pg.locator("#sourceFiles").set_input_files([points,primary]);expect(pg.locator("#launchPoint")).to_be_enabled(timeout=60000)
  saved=[]
  for i,radius in enumerate((0,25),1):
   pp=child(author,pg,"#launchPoint");expect(pp.locator("#projectLinkStatus")).to_contain_text("Sources ready",timeout=60000)
   pp.locator("#semantics").select_option("representative")
   if radius:pp.locator("#guidedAdvanced summary").click();pp.locator("#radius").fill(str(radius))
   pp.locator("#analyze").click();pp.locator("#results").wait_for();enter_note(pp,notes[i-1])
   ev=download(pp,"#jsonExport",f"p10-evidence-{i}.json")
   assert ev.read_bytes()==baseline[i-1][0].read_bytes()
   pp.locator("#recordProjectRun").click();expect(pp.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=60000)
   expect(pg.locator("#runs .run-row")).to_have_count(i)
  pg.locator(".p-compare").scroll_into_view_if_needed();pg.screenshot(path=out/"p10-author-compare.png")
  expect(pg.locator("#comparisonResults")).to_contain_text("14 / 102");expect(pg.locator("#comparisonResults")).to_contain_text("Notes changed: 1");expect(pg.locator("#comparisonResults")).to_contain_text("Radius (m): 0")
  handoff=download(pg,"#saveManifest","nyc-two-run-handoff.json");manifest=json.loads(handoff.read_bytes());runs=manifest["runs"]
  assert len(runs)==2 and all(r["sources"]==refs for r in runs)
  assert all(r["experiment"]["review_project"]["config"]["radius_m"]==expected for r,expected in zip(runs,(0,25)))
  assert all(r["experiment"]["review_project"]["review_notes"]["point-000001"]==note for r,note in zip(runs,notes))
  assert all(r["result_sha256"]==json.loads(ev.read_bytes())["result"]["sha256"] for r,(ev,_) in zip(runs,baseline))
  assert all(k not in handoff.read_text(encoding="utf8") for k in ('"geometry"','"coordinates"','"properties"'))
  author.close()
  # Fresh browser context, only the handoff and original input files.
  reviewer=ctx(b,new);pg=reviewer.new_page();pg.goto(new+"/project")
  pg.locator("#openManifest").set_input_files(handoff);expect(pg.locator("#runs .run-row")).to_have_count(2)
  expect(pg.locator("[data-replay]").first).to_be_disabled()
  changed=out/primary.name;changed.write_bytes(primary.read_bytes()+b" ")
  pg.locator("#sourceFiles").set_input_files(changed);expect(pg.locator("#status")).to_contain_text("different file")
  expect(pg.locator("[data-replay]").first).to_be_disabled()
  pg.locator("#sourceFiles").set_input_files([points,primary]);expect(pg.locator("[data-replay]").first).to_be_enabled(timeout=60000)
  expect(pg.locator("#comparisonResults")).to_contain_text("not yet replayed")
  for i,r in enumerate(runs,1):
   pp=child(reviewer,pg,f'[data-replay="{r["experiment"]["sha256"]}"]')
   expect(pp.locator("#projectLinkStatus")).to_contain_text("Recomputed result matches",timeout=60000)
   expect(pg.locator("#runs .run-row").nth(i-1)).to_contain_text("Recomputed in this session")
   assert pp.evaluate("result.sha256")==r["result_sha256"]
   assert pp.locator("#detail textarea").input_value()==notes[i-1]
   restored=download(pp,"#jsonExport",f"p10-replay-{i}.json")
   assert restored.read_bytes()==baseline[i-1][0].read_bytes()
   pp.locator("#results").evaluate("(e)=>e.scrollTop=0");pp.evaluate("window.scrollTo(0,0)");pp.screenshot(path=out/f"p10-replay-{i}.png")
  expect(pg.locator("#comparisonResults")).to_contain_text("Both computations reproduced")
  pg.locator(".p-runs").scroll_into_view_if_needed();pg.screenshot(path=out/"p10-handoff-reproduced.png")
  pg.locator(".p-compare").scroll_into_view_if_needed();pg.screenshot(path=out/"p10-reproduced-comparison.png")
  # Compare exact opposite orientation, then Chinese mobile.
  pg.locator("#compareBefore").select_option(runs[1]["experiment"]["sha256"]);expect(pg.locator("#comparisonResults")).to_contain_text("Review")
  pg.locator("#compareBefore").select_option(runs[0]["experiment"]["sha256"]);pg.locator("#lang").select_option("zh-CN")
  pg.set_viewport_size({"width":390,"height":844});pg.locator(".p-compare").scroll_into_view_if_needed();pg.screenshot(path=out/"p10-mobile-zh.png");assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
  pg.locator("#lang").select_option("en")
  # Explicitly save a reviewer annotation as a separate revision, never overwrite the original.
  pp=child(reviewer,pg,f'[data-replay="{runs[1]["experiment"]["sha256"]}"]')
  expect(pp.locator("#projectLinkStatus")).to_contain_text("Recomputed result matches",timeout=60000)
  pp.locator("#detail textarea").fill("Independent reviewer: keep the original candidate status.")
  pp.locator("#recordProjectRun").click();expect(pp.locator("#projectLinkStatus")).to_contain_text("Recorded result",timeout=60000)
  expect(pg.locator("#runs .run-row")).to_have_count(3)
  final=json.loads(download(pg,"#saveManifest","nyc-with-reviewer-revision.json").read_bytes())
  assert final["runs"][:2]==runs
  assert final["runs"][2]["result_sha256"]==runs[1]["result_sha256"]
  assert final["runs"][2]["experiment"]["sha256"]!=runs[1]["experiment"]["sha256"]
  assert final["runs"][2]["experiment"]["review_project"]["review_notes"]["point-000001"].startswith("Independent reviewer:")
  reviewer.close();b.close()
 assert not errors and not external,(errors,external)
 report=dict(source_hashes=refs,point_count=102,polygon_count=39,baseline_project_files=2,baseline_original_file_picker_events=4,
             p10_handoff_files=1,p10_original_file_picker_events=1,baseline_successful_reopens=2,p10_actual_replays=2,
             handoff_bytes=handoff.stat().st_size,baseline_individual_manifest_bytes=sum(x[1].stat().st_size for x in baseline),
             raw_source_bytes_in_handoff=False,baseline_run_references=old_manifest["runs"],
             p10_runs=[{**{k:v for k,v in r.items() if k!="experiment"},"experiment_sha256":r["experiment"]["sha256"],"radius_m":r["experiment"]["review_project"]["config"]["radius_m"]} for r in runs],
             evidence_sha256=[sha(ev.read_bytes()) for ev,_ in baseline],category_transitions={"unmatched_to_review":14},same_name_rejected=True,review_revision_preserved=True,external=external,errors=errors)
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
