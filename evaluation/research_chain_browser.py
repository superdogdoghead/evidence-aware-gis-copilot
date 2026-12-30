"""Public Kiel task: actual single-page P0→P1→optional P2, exact re-open and negative tests."""
import argparse,csv,hashlib,json,math,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

def sha(x):return hashlib.sha256(x).hexdigest()
def eq(a,b):return math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-8)
def capture(pg,d,name):
 pg.locator("#researchChain").evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})")
 pg.screenshot(path=d/(name+".png"))
 stats=pg.evaluate(r"""() => {
 const text=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 while(w.nextNode()){
  const t=w.currentNode,p=t.parentElement,s=t.textContent.trim().replace(/\s+/g,' ');
  if(!s||p.closest('script,style,svg title,[hidden]')||!p.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))continue;
  const closed=p.closest('details:not([open])');if(closed&&!closed.querySelector(':scope > summary')?.contains(p))continue;
  const r=document.createRange();r.selectNodeContents(t);
  const onScreen=[...r.getClientRects()].some(b=>{let l=Math.max(b.left,0),rr=Math.min(b.right,innerWidth),top=Math.max(b.top,0),bb=Math.min(b.bottom,innerHeight);if(rr<=l||bb<=top)return false;const hit=document.elementFromPoint((l+rr)/2,(top+bb)/2);return hit===p||p.contains(hit)});
  if(onScreen)text.push(s)
 }
 let visible={};for(const id of ['rcCounts','rcMethods','rcInsight','rcBars','rcMaps','rcBundle','rcScope']){let e=document.getElementById(id);if(e){let b=e.getBoundingClientRect();visible[id]=b.width>0&&b.height>0&&b.top>=0&&b.bottom<=innerHeight}}
 return {chars:text.join(' ').length,words:text.join(' ').split(/\s+/).length,viewport:[innerWidth,innerHeight],visible,text}
 }""")
 (d/(name+".json")).write_text(json.dumps(stats,ensure_ascii=False,indent=2))

def main():
 a=argparse.ArgumentParser()
 for name in ("out","archive","case","chrome"):a.add_argument(name,type=Path)
 p=a.parse_args();d=p.out.resolve();d.mkdir(parents=True,exist_ok=True);case=p.case.resolve();archive=p.archive.resolve()
 prior=json.loads((case/"audit.json").read_text());qgis=json.loads((case/"qgis-reference.json").read_text());qrows={r["id"]:r for r in qgis["rows"]}
 actions=[];errors=[];external=[]
 with serve(Path(__file__).resolve().parents[1],d) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome.resolve()),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  def start(phase):
   c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True);c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()));pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.goto(url+"/home")
   act(pg,phase,"click",'[data-task="guided-cross-scale"]');act(pg,phase,"select_option","#lang","en")
   return c,pg
  def act(pg,phase,method,selector,*args,**kwargs):
   actions.append([phase,method,selector]);return getattr(pg.locator(selector),method)(*args,**kwargs)
  def steps(pg,phase,items):
   for meth,sel,*args in items:act(pg,phase,meth,sel,*args)
  def download(pg,phase,button,name):
   actions.append([phase,"download",button])
   with pg.expect_download() as h:pg.locator(button).click()
   dest=d/name;h.value.save_as(dest);return dest.read_bytes()
  def prepare(pg,phase):
   l=pg.locator
   steps(pg,phase,[("click","#csvZensus"),("fill","#csvValue","a1950bis1959"),("fill","#csvScope","[43290,34680,43300,34690]"),("click","#clipBoundsPreset"),("set_input_files","#clipFile",archive)])
   l("#clipMember").wait_for(state="visible");act(pg,phase,"select_option","#clipMember",label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_100m-Gitter.csv")
   steps(pg,phase,[("check","#clipConfirm"),("click","#clipRun")]);expect(l("#clipStatus")).to_contain_text("66 /",timeout=120000)
   steps(pg,phase,[("check","#confirm"),("check","#csvConfirmed"),("click","#run")]);l("#crossScalePanel").wait_for(state="visible")
   steps(pg,phase,[("click","#csPreset"),("fill","#csIndicator","Buildings constructed 1950–1959"),("fill","#csUnit","buildings"),("fill","#csDate","2022-05-15"),("fill","#csReference","Destatis Zensus 2022 published grid"),("click","#csClipOpen"),("click","#clipBoundsPreset")])
   act(pg,phase,"select_option","#clipMember",label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_1km-Gitter.csv")
   steps(pg,phase,[("check","#clipConfirm"),("click","#clipRun")]);expect(l("#clipStatus")).to_contain_text("1 /",timeout=120000)
   assert l("#csConnectedMode").is_checked()
   def weight(name):
    act(pg,phase,"set_input_files","#csWeightFile",case/(name+".tif"));pg.get_by_text(name+".tif",exact=True).first.wait_for()
    steps(pg,phase,[("fill","#csWeightUnit","fraction of cell area"),("fill","#csWeightReference","OSM current closed way polygons: "+name+"; proxy not contemporaneous or complete; no tuning"),("check","#csWeightConfirm"),("check","#csConfirm"),("click","#csRun")]);expect(l("#csBundle")).to_be_enabled(timeout=60000)
   weight("explicit-residential");act(pg,phase,"click","#rcPin");expect(l("#rcPinned")).to_contain_text("Weight A retained")
   weight("all-building");expect(l("#rcCompare")).to_be_enabled();act(pg,phase,"check","#rcSensitivity")
  c,pg=start("main");l=pg.locator;prepare(pg,"main");act(pg,"main","click","#rcCompare");expect(l("#rcBundle")).to_be_enabled(timeout=120000)
  assert "Same-source" in l("#rcResults").inner_text() and "100" in l("#rcCounts").inner_text() and "66" in l("#rcCounts").inner_text() and "34" in l("#rcCounts").inner_text()
  data=download(pg,"main","#rcBundle","linked.zip")
  with zipfile.ZipFile(d/"linked.zip") as z:
   assert z.testzip() is None;m=json.loads(z.read("manifest.json"));r=json.loads(z.read("chain.json"));assert m["chain_sha256"]==r["sha256"]
   for name,v in m["artifacts"].items():assert sha(z.read(name))==v["sha256"] and len(z.read(name))==v["bytes"]
   assert m["raw_inputs_included"] is False
   parent_hashes=[]
   for name,old in [("A","explicit-residential"),("B","all-building")]:
    with zipfile.ZipFile(__import__("io").BytesIO(z.read("parents/"+name+".zip"))) as zp:
     parent=json.loads(zp.read("evidence/reconciliation.json"));parent_hashes.append(parent["sha256"])
     assert parent["sha256"]==json.loads((case/(old+"-evidence.json")).read_text())["sha256"]
   assert [p["sha256"] for p in r["parents"]]==parent_hashes
   assert r["support"]["totals"]["expected"]==100 and r["support"]["totals"]["published"]==66 and r["support"]["totals"]["unpublished"]==34
   assert len(r["support"]["slots"])==100 and r["support"]["fine_preclip"]["archive_sha256"]==sha(archive.read_bytes())
   s=r["scenario"];assert s["sample"]["roster_n"]==100 and s["sample"]["common_n"]==s["sample"]["reference_scored_n"]==66 and s["config"]["reference"]["relationship"]=="same_source"
   slots={c["slot_id"]:c for c in r["support"]["slots"]}
   for row in s["rows"]:
    slot=slots[row["stable_id"]]
    if slot["published_value"] is None:assert row["values"]==[None]*3 and row["observation"] is None
    else:
     qr=qrows[slot["stable_id"]];assert row["observation"]==qr["observed"] and all(eq(x,y) for x,y in zip(row["values"],qr["values"]))
   for model,q in zip(s["models"],qgis["metrics"]):assert eq(model["common_total"],q["total"]) and eq(model["reference_metrics"]["mae"],q["mae"]) and eq(model["reference_metrics"]["rmse"],q["rmse"]) and eq(model["reference_metrics"]["mean_absolute_relative_error"],q["mare"])
   ir=r["interval"];assert ir["config"]["kind"]=="sensitivity_range" and ir["sample"]["roster_n"]==100 and ir["sample"]["common_n"]==66 and ir["sample"]["reference_scored_n"] is None and ir["score_source"] is None
   assert all(eq(x["mean_width_common"],y) for x,y in zip(ir["methods"],prior["interval_width"]))
   assert json.loads(z.read("scenario/evidence.json"))==s and json.loads(z.read("interval/evidence.json"))==ir
   (d/"chain.json").write_bytes(z.read("chain.json"))
  capture(pg,d,"chain-desktop")
  assert not l("#rcControls").evaluate("(e)=>e.open") and not l("#csPrevious").evaluate("(e)=>e.open") and not l("#rcEvidence").evaluate("(e)=>e.open")
  assert l("#rcMaps svg").count()==3 and l("#rcMaps svg rect[data-slot-id]").count()==300
  assert l("#rcMaps svg rect[data-slot-id][data-error=\"\"]").count()==102
  for i in range(3):
   cells=l("#rcMaps svg").nth(i).locator("rect[data-slot-id]").evaluate_all("(els)=>els.map(e=>[e.dataset.slotId,e.dataset.error])")
   expected={row["stable_id"]:row["errors"][i]["signed_error"] if row["errors"][i] else None for row in s["rows"]}
   assert all((v=="" and expected[k] is None) or (v!="" and eq(float(v),expected[k])) for k,v in cells)
  pg.set_viewport_size({"width":390,"height":844});l("#lang").select_option("zh-CN");assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth+1");capture(pg,d,"chain-mobile")
  l("#lang").select_option("en")
  # Changing a declaration clears the linked output immediately; after recompute incompatible context cannot compare.
  l("#rcEdit").click();l("#csUnit").fill("kWh");assert l("#rcBundle").is_disabled() and l("#rcResults").is_hidden();l("#csConfirm").check();l("#csRun").click();expect(l("#csBundle")).to_be_enabled(timeout=60000);assert l("#rcCompare").is_disabled();expect(l("#rcPinned")).to_contain_text("changed")
  c.close()
  # Fresh session: exact original archive and both weights; restore saved chain.
  c,pg=start("reopen");l=pg.locator;prepare(pg,"reopen")
  steps(pg,"reopen",[("click","#rcReopen summary"),("set_input_files","#rcSaved",d/"chain.json")]);expect(l("#rcVerify")).to_be_enabled();assert l("#rcCompare").is_disabled()
  act(pg,"reopen","click","#rcVerify");expect(l("#rcBundle")).to_be_enabled(timeout=120000);expect(l("#rcStatus")).to_contain_text("matches saved evidence")
  assert download(pg,"reopen","#rcBundle","reopened.zip")==data
  l("#rcControls > summary").click();tampered=json.loads((d/"chain.json").read_text());tampered["support"]["totals"]["expected"]=2;(d/"tampered.json").write_text(json.dumps(tampered))
  l("#rcSaved").set_input_files(d/"tampered.json");expect(l("#rcVerify")).to_be_enabled();l("#rcVerify").click();expect(l("#rcStatus")).to_contain_text("seal mismatch");assert l("#rcBundle").is_disabled()
  l("#rcSaved").set_input_files(d/"chain.json");expect(l("#rcVerify")).to_be_enabled();l("#rcSensitivity").uncheck();l("#rcVerify").click();expect(l("#rcStatus")).to_contain_text("differs");assert l("#rcBundle").is_disabled()
  l("#rcClearSaved").click();l("#rcCompare").click();expect(l("#rcBundle")).to_be_enabled(timeout=120000)
  with pg.expect_download() as h:l("#rcBundle").click()
  h.value.save_as(d/"without-ranges.zip")
  with zipfile.ZipFile(d/"without-ranges.zip") as z:assert json.loads(z.read("chain.json"))["interval"] is None and "interval/evidence.json" not in z.namelist()
  c.close();b.close()
 assert not errors and not external,(errors,external)
 main=[x for x in actions if x[0]=="main"];report={"baseline_actions":sum(v for k,v in prior["counts"].items() if "reopen" not in k),"main_actions":len(main),"original_input_selections":sum(x[1]=="set_input_files" for x in main),"intermediate_selections":0,"workspace_transitions":0,"downloads":sum(x[1]=="download" for x in main),"chain_sha256":r["sha256"],"parent_hashes":parent_hashes,"actions":actions,"metrics":[x["reference_metrics"] for x in s["models"]],"interval_width":[x["mean_width_common"] for x in ir["methods"]],"external_requests":external,"page_errors":errors}
 (d/"audit.json").write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!="actions"},indent=2))
if __name__=="__main__":main()
