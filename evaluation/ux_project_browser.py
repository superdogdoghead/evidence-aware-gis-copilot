"""Fresh-browser project restore, wrong input and tamper rejection."""
import argparse,json,hashlib,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve
def main():
 a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("evidence",type=Path);a.add_argument("fine",type=Path);a.add_argument("coarse",type=Path);a.add_argument("weight",type=Path);a.add_argument("chrome");a.add_argument("--project",type=Path);a.add_argument("--bundle",type=Path);p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 e=p.evidence.read_bytes();manifest={"schema":"grid-research-project/1","evidence":e.decode(),"evidence_bytes_sha256":hashlib.sha256(e).hexdigest()};project=out/"project.json";project.write_text(p.project.read_text(encoding="utf-8") if p.project else json.dumps(manifest),encoding="utf-8");assert json.loads(project.read_text(encoding="utf-8"))==manifest
 with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=p.chrome,headless=True,args=["--no-sandbox","--no-proxy-server"]);c=b.new_context(viewport={"width":1600,"height":1000},accept_downloads=True);page=c.new_page();l=page.locator;page.goto(url+"/home");l('[data-task="guided-cross-scale"]').click();l("#lang").select_option("zh-CN");l("#projectPanel summary").click()
  bad=out/"tampered.json";bad.write_text(json.dumps({**manifest,"evidence":manifest["evidence"]+" "}),encoding="utf8");l("#projectFile").set_input_files(bad);page.get_by_text("seal mismatch",exact=False).wait_for();assert l("#projectApply").is_disabled()
  l("#projectFile").set_input_files(project);l("#projectApply").wait_for();expect(l("#projectApply")).to_be_enabled();l("#projectApply").click();assert l("#crs").input_value()=="EPSG:3035";assert not l("#confirm").is_checked();assert l("#run").is_disabled()
  l("#projectBindfine").set_input_files({"name":"wrong.csv","mimeType":"text/csv","buffer":b"id,x,y\n1,0,0\n"});expect(l("#projectStatefine")).to_contain_text("被拒绝");assert l("#run").is_disabled()
  for k,path in [("fine",p.fine),("coarse",p.coarse),("weight",p.weight)]:
   l("#projectBind"+k).set_input_files(path.resolve());expect(l("#projectState"+k)).to_contain_text("原件字节指纹匹配",timeout=180000)
  l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible");l("#crossScalePanel").wait_for(state="visible");assert l("#csRun").is_disabled() and l("#csVerify").is_disabled();l("#csWeightConfirm").check();l("#csConfirm").check();assert l("#csVerify").is_enabled();l("#csVerify").click();page.get_by_text("重算与已保存证据一致。",exact=True).wait_for(timeout=60000)
  with page.expect_download() as h:l("#csJSON").click()
  dest=out/"reopened.json";h.value.save_as(dest);assert dest.read_bytes()==e
  with page.expect_download() as h:l("#csProjectSave").click()
  h.value.save_as(out/"restored-project.json");assert json.loads((out/"restored-project.json").read_text(encoding="utf-8"))["evidence"]==manifest["evidence"]
  if p.bundle:
   with page.expect_download() as h:l("#csBundle").click()
   h.value.save_as(out/"restored-bundle.zip");assert (out/"restored-bundle.zip").read_bytes()==p.bundle.read_bytes()
  page.screenshot(path=out/"restored.png");b.close()
 print("PASS restore definitions, rejected tampered manifest + wrong original, rebind + byte-identical verified result")
if __name__=="__main__":main()
