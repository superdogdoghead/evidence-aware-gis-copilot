"""P20 frozen Flensburg offline acceptance with pre-existing exact originals.
No network acquisition. Both frozen packs accepted; their fingerprints differ.
"""
import argparse,hashlib,io,json,zipfile,os,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve
from flensburg_independent_reference import check
from evidence_reception_browser import members
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from public_case import local_pack,PACKS
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
 ap=argparse.ArgumentParser()
 for k in ("out","pack","chrome"):ap.add_argument(k,type=Path)
 a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 pack=a.pack.resolve();pack_id=local_pack(pack);assert pack_id, "Frozen exact pack unavailable"
 frozen={n:sha((pack/n).read_bytes()) for n in PACKS[pack_id]}
 for k in ("TMP","TEMP","TMPDIR"):os.environ[k]=str(out)
 os.environ["GIS_COPILOT_PUBLIC_CASE_DIR"]=str(pack)
 errors=[];external=[];runs=[]
 with serve(ROOT,out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=str(a.chrome.resolve()),headless=True,args=["--no-sandbox","--no-proxy-server","--disable-background-networking"])
  for mobile in (False,True):
   c=b.new_context(viewport={"width":390 if mobile else 1600,"height":844 if mobile else 1000},accept_downloads=True,has_touch=mobile,is_mobile=mobile)
   c.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
   c.on("page",lambda pg:pg.on("pageerror",lambda e:errors.append(str(e))))
   p=c.new_page();p.goto(url+"/home");p.locator('[data-case="flensburg"]').click();p.locator("#lang").select_option("en")
   expect(p.locator("#caseStatus")).to_contain_text("ready",timeout=20000)
   if mobile:
    files=[pack/name for name in PACKS[pack_id]]
    source=files[2].read_bytes();tampered=source[:100]+bytes([source[100]^1])+source[101:]
    p.locator("#caseFiles").set_input_files([{"name":f.name,"mimeType":"application/octet-stream","buffer":tampered if f==files[2] else f.read_bytes()} for f in files])
    expect(p.locator("#caseStatus")).to_contain_text("Wrong or modified",timeout=25000)
    assert p.locator("#caseRun").is_disabled() and p.locator("#rcResults").is_hidden()
    p.locator("#caseFiles").set_input_files(files);expect(p.locator("#caseStatus")).to_contain_text("verified",timeout=25000)
   p.locator("#caseRun").click();expect(p.locator("#caseStatus")).to_contain_text("Experiment complete",timeout=180000)
   expect(p.locator("#rcBundle")).to_be_enabled()
   assert p.locator("#rcMaps svg").count()==3 and p.locator("#rcMaps rect[data-slot-id]").count()==900
   p.locator("#rcMapMetric").select_option("paired")
   p.locator("#rcChartMetric").select_option("paired")
   p.locator("#rcBars button[data-inspect-id]").first.click();expect(p.locator("#rcCellDetail")).to_be_visible()
   if mobile:p.locator("#lang").select_option("zh-CN")
   p.locator("#researchChain").scroll_into_view_if_needed();p.screenshot(path=out/("mobile.png" if mobile else "desktop.png"))
   assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
   if mobile:assert p.evaluate("innerWidth")==390
   def download():
    with p.expect_download() as h:p.locator("#rcBundle").click()
    return Path(h.value.path()).read_bytes()
   raw=download();assert download()==raw
   bundle=out/("mobile.zip" if mobile else "desktop.zip");bundle.write_bytes(raw)
   n=members(raw)
   with zipfile.ZipFile(io.BytesIO(raw)) as z:
    chain=json.loads(z.read("chain.json"))
    assert not any(n.lower().endswith((".tif",".tiff")) for n in z.namelist())
   independent=check(pack,bundle)
   receipt=c.new_page();receipt.goto(url+"/");receipt.locator('a[href="/evidence-check"]').click()
   receipt.locator("#file").set_input_files(bundle);receipt.locator("#check").click();expect(receipt.locator("#results")).to_be_visible(timeout=60000)
   r=receipt.evaluate("outcome");assert r["identity_sha256"]==chain["sha256"] and r["verified_members"]==n
   assert not r["originals_replayed"] and not r["authenticity_verified"]
   assert receipt.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
   runs.append({"mobile":mobile,"chain_sha256":chain["sha256"],"bundle_sha256":sha(raw),"members":n,"support":chain["support"]["totals"],"metrics":[m["reference_metrics"] for m in chain["scenario"]["models"]],"independent":independent})
   print(json.dumps(runs[-1]),flush=True);c.close()
  b.close()
 assert not errors and not external,(errors,external)
 assert runs[0]["chain_sha256"]==runs[1]["chain_sha256"] and runs[0]["bundle_sha256"]==runs[1]["bundle_sha256"]
 assert frozen=={n:sha((pack/n).read_bytes()) for n in PACKS[pack_id]}
 (out/"report.json").write_text(json.dumps({"pack":pack_id,"source_hashes":frozen,"runs":runs,"external_requests":len(external),"page_errors":len(errors)},indent=2),encoding="utf-8")
if __name__=="__main__":main()
