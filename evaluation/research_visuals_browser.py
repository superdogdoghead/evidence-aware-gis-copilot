"""P9 actual browser comparison on public Flensburg and independent synthetic intervals."""
import argparse,csv,hashlib,json,math,random,zipfile
from pathlib import Path
from statistics import NormalDist
import numpy as np
import rasterio
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def save(path,header,rows):
 with path.open("w",encoding="utf-8-sig",newline="") as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
def eq(x,y):return math.isclose(x,y,abs_tol=1e-10,rel_tol=1e-10)
def stats(values):
 a=np.array(values,dtype=float);return {"n":len(a),"min":float(a.min()),"q1":float(np.quantile(a,.25)),"median":float(np.median(a)),"q3":float(np.quantile(a,.75)),"max":float(a.max()),"negative":int((a<0).sum()),"tie":int((a==0).sum()),"positive":int((a>0).sum())}
def check_stats(got,expected):
 assert set(got)==set(expected)
 for k,v in expected.items():assert eq(got[k],v),(k,got[k],v)
def main():
 a=argparse.ArgumentParser()
 for k in ("out","baseline","bundle","flensburg","chrome"):a.add_argument(k,type=Path)
 a.add_argument("--allow-handoff-provenance-change",action="store_true")
 p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(p.bundle) as z:
  pair=json.loads(z.read("evidence/paired-validation.json"))
  (out/"public-reference.csv").write_bytes(z.read("derived/published-observations.csv"))
 models=out/"public-scenarios.csv";public_ref=out/"public-reference.csv";pubinterval=out/"public-sensitivity.csv"
 mr=[];ir=[]
 for r in pair["rows"]:
  u=r["models"]["uniform"]["estimate"];w=r["models"]["auxiliary"]["estimate"]
  mr.append([r["stable_id"],u,w,(u+w)/2]);ir.append([r["stable_id"],.85*u,1.15*u,u,.85*w,1.15*w,w])
 save(models,["id","Uniform","Raster-weighted","50-50 mixture"],mr)
 header=["id","a_lo","a_hi","a_point","b_lo","b_hi","b_point"];save(pubinterval,header,ir)
 rng=random.Random(20261230);quantile=NormalDist().inv_cdf(.95);mrows=[];orows=[]
 for i in range(100):
  ident=f"S{i:03}";mu=i%11-5;sigma=1+(i%4)*.3
  a_lo,a_hi=mu-quantile*sigma,mu+quantile*sigma;b_lo,b_hi=mu-quantile*.55*sigma,mu+quantile*.55*sigma
  if i==98:b_hi=None
  if i==99:a_lo,a_hi=a_hi,a_lo
  mrows.append([ident,a_lo,a_hi,mu,b_lo,b_hi,mu+10 if i==0 else mu]);y=rng.gauss(mu,sigma)
  if i==96:orows.append([ident,None])
  elif i!=97:orows.append([ident,y])
 orows.append(["outside",0]);synthetic=out/"synthetic-intervals.csv";synref=out/"synthetic-reference.csv";save(synthetic,header,mrows);save(synref,["id","observed"],orows)
 archive=p.flensburg/"census.zip";weightA=p.flensburg/"residential-footprint-density.tif";weightB=out/"sqrt-residential-density.tif"
 with rasterio.open(weightA) as src:
  profile=src.profile.copy();data=src.read(1);assert (data>=0).all() and np.isfinite(data).all()
  with rasterio.open(weightB,"w",**profile) as dst:dst.write(np.sqrt(data),1)
 errors=[];external=[];report={};signatures={}
 def start(b,url,task):
  c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True);c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()));pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));pg.set_default_timeout(12000);pg.goto(url+"/home")
  pg.locator('[data-task="'+task+'"]').click();pg.locator("#lang").select_option("en");return c,pg
 def download(pg,id,name):
  with pg.expect_download() as h:pg.locator(id).click()
  dest=out/name;h.value.save_as(dest);return dest.read_bytes()
 def capture(pg,name,anchor="#results"):
  pg.locator(anchor).evaluate("(e)=>e.scrollIntoView({block:'start',behavior:'instant'})");pg.screenshot(path=out/(name+".png"))
 def mobile(pg,name,anchor="#results"):
  pg.set_viewport_size({"width":390,"height":844});pg.locator("#lang").select_option("zh-CN");capture(pg,name,anchor);assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1");pg.set_viewport_size({"width":1600,"height":1000});pg.locator("#lang").select_option("en")
 def setup_scenario(pg):
  l=pg.locator;l("#scenarioFile").set_input_files(models);expect(l("#fileStatus")).to_contain_text("Loaded");l("#refPanel summary").click();l("#refFile").set_input_files(public_ref);expect(l("#refStatus")).to_contain_text("Loaded")
  for col in ["Uniform","Raster-weighted","50-50 mixture"]:l("#variants").get_by_text(col,exact=True).click()
  l("#baseline").select_option("Uniform")
  for k,v in {"quantity":"Vor1919 count","unit":"buildings","period":"2022-05-15","support":"Published 100 m Flensburg support","source":"Public Flensburg P0 evidence; 50/50 mixture defined before comparison"}.items():l("#"+k).fill(v)
  l("#semantics").select_option("additive_total");l("#copyRef").click();l("#refSource").fill("Published fine rows, same-source not independent");l("#relationship").select_option("same_source");l("#refConfirm").check();l("#confirm").check();l("#run").click();expect(l("#results")).to_be_visible(timeout=60000)
 def setup_interval(pg,kind,source,ref=None):
  l=pg.locator;l("#intervalFile").set_input_files(source);expect(l("#fileStatus")).to_contain_text("Loaded")
  if ref:l("#refPanel summary").click();l("#refFile").set_input_files(ref);expect(l("#refStatus")).to_contain_text("Loaded")
  for i,prefix in enumerate(("a","b")):
   l(f"#method{i}_label").fill(["Method A","Method B"][i]);l(f"#method{i}_lower").select_option(prefix+"_lo");l(f"#method{i}_upper").select_option(prefix+"_hi");l(f"#method{i}_point").select_option(prefix+"_point")
  l("#kind").select_option(kind)
  if ref:l("#nominal").fill("90")
  for k,v in {"quantity":"Outcome" if ref else "Vor1919 count","unit":"synthetic units" if ref else "buildings","period":"Synthetic draw" if ref else "2022-05-15","support":"Synthetic independent IDs" if ref else "Published Flensburg 100m cells","source":"Frozen synthetic Gaussian predictions" if ref else "Deterministic illustrative ±15% of public estimates; not probability or B2","pointStatistic":"declared point estimate"}.items():l("#"+k).fill(v)
  if ref:l("#copyRef").click();l("#refSource").fill("Synthetic independent Gaussian draws, illustrative DGP");l("#relationship").select_option("independent");l("#refConfirm").check()
  l("#confirm").check();l("#run").click();expect(l("#results")).to_be_visible(timeout=60000)
 def prepare_grid(pg):
  l=pg.locator;l("#csvZensus").click();l("#csvScope").fill("[42820,35190,42850,35200]");l("#clipBoundsPreset").click();l("#clipFile").set_input_files(archive)
  l("#clipMember").wait_for(state="visible");l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_100m-Gitter.csv")
  l("#clipConfirm").check();l("#clipRun").click();expect(l("#clipStatus")).to_contain_text("141 /",timeout=120000)
  l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#crossScalePanel").wait_for()
  l("#csPreset").click();l("#csIndicator").fill("Buildings constructed before 1919");l("#csUnit").fill("buildings");l("#csDate").fill("2022-05-15");l("#csReference").fill("Destatis Zensus 2022 published grid")
  l("#csClipOpen").click();l("#clipBoundsPreset").click();l("#clipMember").select_option(label="Gebaeude_nach_Baujahr/Zensus2022_Baujahr_JZ_1km-Gitter.csv")
  l("#clipConfirm").check();l("#clipRun").click();expect(l("#clipStatus")).to_contain_text("3 /",timeout=120000)
  assert l("#csConnectedMode").is_checked()
  for i,w in enumerate((weightA,weightB)):
   l("#csWeightFile").set_input_files(w);expect(l("#csWeightBand option")).to_have_count(1,timeout=60000)
   l("#csWeightUnit").fill("relative density");l("#csWeightReference").fill(["OSM mapped residential footprint density, predeclared","Square root of the same OSM residential density, deterministic transform, no fitting"][i])
   l("#csWeightConfirm").check();l("#csConfirm").check();l("#csRun").click();expect(l("#csBundle")).to_be_enabled(timeout=60000)
   if i==0:l("#rcPin").click()
  l("#rcSensitivity").check();l("#rcCompare").click();expect(l("#rcBundle")).to_be_enabled(timeout=120000)
 with serve(p.baseline.resolve(),out) as base,serve(ROOT,out) as new,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  for phase,url in [("before",base),("after",new)]:
   print(phase,"scenario",flush=True);signatures[phase]={}
   c,pg=start(b,url,"guided-scenario");l=pg.locator;setup_scenario(pg)
   raw=download(pg,"#evidence",phase+"-scenario.json");r=json.loads(raw);signatures[phase]["scenario"]=sha(raw);signatures[phase]["scenario_csv"]=sha(download(pg,"#csv",phase+"-scenario.csv"))
   assert r["sample"]["reference_scored_n"]==141;capture(pg,phase+"-scenario")
   if phase=="after":
    assert l("#chartMetric").input_value()=="pairedAbs";assert l("#bars").get_attribute("data-sample-n")=="141"
    for subset,n in [("all",141),("zero",93),("positive",48)]:
     l("#pairedSubset").select_option(subset);assert l("#bars").get_attribute("data-sample-n")==str(n)
     for j in (1,2):
      rows=[z for z in r["rows"] if z["status"]=="scored" and (subset=="all" or (z["observation"]==0 if subset=="zero" else z["observation"]>0))]
      expected=stats([z["errors"][j]["absolute_error"]-z["errors"][0]["absolute_error"] for z in rows])
      got=json.loads(l(f'#bars [data-method-index="{j}"]').get_attribute("data-stats"));check_stats(got,expected);report[f"scenario_abs_{subset}_{j}"]=expected
     capture(pg,"after-scenario-"+subset)
    l("#chartMetric").select_option("pairedRelative");assert l("#bars").get_attribute("data-sample-n")=="48"
    for j in (1,2):
     expected=stats([100*(z["errors"][j]["relative_absolute_error"]-z["errors"][0]["relative_absolute_error"]) for z in r["rows"] if z["status"]=="scored" and z["observation"]>0])
     check_stats(json.loads(l(f'#bars [data-method-index="{j}"]').get_attribute("data-stats")),expected)
    l("#bars button[data-inspect-id]").first.click();expect(l("#bars .rv-detail")).to_be_visible();capture(pg,"after-scenario-relative-detail");mobile(pg,"after-scenario-mobile")
    l("#chartMetric").select_option("mae");assert l("#bars progress").count()==3
   c.close()
   print(phase,"public sensitivity",flush=True);c,pg=start(b,url,"guided-interval");l=pg.locator;setup_interval(pg,"sensitivity_range",pubinterval)
   raw=download(pg,"#evidence",phase+"-sensitivity.json");r=json.loads(raw);signatures[phase]["sensitivity"]=sha(raw);signatures[phase]["sensitivity_csv"]=sha(download(pg,"#csv",phase+"-sensitivity.csv"));assert r["sample"]["common_n"]==141 and r["sample"]["reference_scored_n"] is None and r["score_source"] is None
   capture(pg,phase+"-sensitivity")
   if phase=="after":
    assert l("#chartMetric").input_value()=="widthDistribution";assert l("#chartMetric option[value=coverage]").is_disabled() and l("#chartMetric option[value=score]").is_disabled() and l("#chartMetric option[value=predictiveSummary]").is_disabled()
    for j in (0,1):check_stats(json.loads(l(f'#bars [data-method-index="{j}"]').get_attribute("data-stats")),stats([z["methods"][j]["width"] for z in r["rows"] if all(m["status"]=="valid" for m in z["methods"])]))
    l("#chartMetric").select_option("sampleView");expect(l("#intervalSample")).to_be_visible();assert "unscored" in l("#bars").inner_text();capture(pg,"after-sensitivity-sample")
   c.close()
   print(phase,"synthetic prediction",flush=True);c,pg=start(b,url,"guided-interval");l=pg.locator;setup_interval(pg,"central_prediction",synthetic,synref)
   raw=download(pg,"#evidence",phase+"-interval.json");r=json.loads(raw);signatures[phase]["interval"]=sha(raw);signatures[phase]["interval_csv"]=sha(download(pg,"#csv",phase+"-interval.csv"))
   assert r["sample"]["common_n"]==98 and r["sample"]["reference_scored_n"]==96
   capture(pg,phase+"-predictive")
   if phase=="after":
    assert l("#chartMetric").input_value()=="predictiveSummary" and l("#bars").get_attribute("data-sample-n")=="96"
    observed=dict(orows);expected=[]
    for i,idx in enumerate((1,4)):
     ps=[(row[idx],row[idx+1],observed[row[0]]) for row in mrows if row[2]>=row[1] and row[5] is not None and row[5]>=row[4] and observed.get(row[0]) is not None];n=len(ps);below=sum(y<lo for lo,hi,y in ps);above=sum(y>hi for lo,hi,y in ps);covered=n-below-above
     vals=dict(covered=covered,below=below,above=above,width=sum(hi-lo for lo,hi,y in ps)/n,coverage=100*covered/n,score=sum(hi-lo+20*max(lo-y,0)+20*max(y-hi,0) for lo,hi,y in ps)/n)
     row=l("#bars .rv-pred-row").nth(i)
     for k,v in vals.items():assert eq(float(row.get_attribute("data-"+k)),v)
     expected.append(vals)
    report["predictive_metrics"]=expected;mobile(pg,"after-predictive-mobile")
    l("#chartMetric").select_option("sampleView");l("#intervalSample").select_option("S099");assert "Invalid or missing bounds" in l("#bars").inner_text();l("#intervalSample").select_option("S000");assert "Scored common outcome" in l("#bars").inner_text();capture(pg,"after-predictive-sample")
   c.close()
   print(phase,"public linked grid",flush=True);c,pg=start(b,url,"guided-cross-scale");l=pg.locator;prepare_grid(pg)
   raw=download(pg,"#rcBundle",phase+"-linked.zip");signatures[phase]["grid_zip"]=sha(raw)
   with zipfile.ZipFile(out/(phase+"-linked.zip")) as z:r=json.loads(z.read("chain.json"))
   signatures[phase]["grid_chain"]=r["sha256"];assert r["support"]["totals"]["published"]==141 and r["support"]["totals"]["unpublished"]==159 and r["scenario"]["sample"]["reference_scored_n"]==141
   capture(pg,phase+"-grid","#researchChain")
   if phase=="after":
    assert l("#rcMaps svg").count()==3 and l("#rcMaps rect[data-slot-id]").count()==900
    l("#rcMapMetric").select_option("paired");rows={x["stable_id"]:x for x in r["scenario"]["rows"]}
    for i in range(3):
     actual=l("#rcMaps svg").nth(i).locator("rect[data-slot-id]").evaluate_all("(els)=>els.map(e=>[e.dataset.slotId,e.dataset.mapValue])")
     for k,v in actual:
      row=rows[k];ex=None if not row["errors"][i] else row["errors"][i]["absolute_error"]-row["errors"][0]["absolute_error"]
      assert (v=="" and ex is None) or (v!="" and eq(float(v),ex)),(k,v,ex)
    missing=next(slot["slot_id"] for slot in r["support"]["slots"] if slot["published_value"] is None)
    l("#rcCellSelect").select_option(missing);assert l("#rcMaps rect[data-selected=true]").count()==3;expect(l("#rcCellDetail")).to_contain_text("Not scored")
    scored=next(slot["slot_id"] for slot in r["support"]["slots"] if slot["published_value"] is not None)
    l("#rcMaps svg").nth(1).locator('rect[data-slot-id="'+scored+'"]').click();assert l("#rcCellSelect").input_value()==scored;assert l("#rcMaps rect[data-selected=true]").count()==3
    expect(l("#rcCellDetail")).to_contain_text("Selected stable ID");l("#rcChartMetric").select_option("paired");assert l("#rcBars").get_attribute("data-sample-n")=="141"
    for j in (1,2):
     ex=stats([row["errors"][j]["absolute_error"]-row["errors"][0]["absolute_error"] for row in r["scenario"]["rows"] if row["status"]=="scored"])
     check_stats(json.loads(l(f'#rcBars [data-method-index="{j}"]').get_attribute("data-stats")),ex);report[f"grid_abs_{j}"]=ex
    l("#rcBars button[data-inspect-id]").first.click();assert l("#rcMaps rect[data-selected=true]").count()==3
    capture(pg,"after-grid-paired","#researchChain");mobile(pg,"after-grid-mobile","#researchChain")
    assert download(pg,"#rcBundle","after-grid-reexport.zip")==raw
    report["real_grid_support"]=r["support"]["totals"];report["real_grid_models"]=[m["reference_metrics"] for m in r["scenario"]["models"]]
   c.close()
  b.close()
 provenance=[]
 if p.allow_handoff_provenance_change:
  from interactive_workspace_browser import verified_provenance_only
  assert {k:v for k,v in signatures["before"].items() if k!="grid_zip"}=={k:v for k,v in signatures["after"].items() if k!="grid_zip"},signatures
  provenance=verified_provenance_only(out/"before-linked.zip",out/"after-linked.zip",p.baseline.resolve(),{"inspector_bridge.py"})
 else:assert signatures["before"]==signatures["after"],signatures
 assert not errors and not external,(errors,external)
 report.update(signatures=signatures["after"],verified_provenance_changes=provenance,errors=errors,external=external)
 (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
