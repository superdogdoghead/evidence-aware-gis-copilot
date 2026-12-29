"""Direct source CSV crop and unsafe ZIP/receipt examples in actual Chromium."""
import argparse,hashlib,zipfile,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
def main():
 a=argparse.ArgumentParser();a.add_argument("out",type=Path);a.add_argument("original",type=Path);a.add_argument("expected",type=Path);a.add_argument("chrome");p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
 bad=out/"unsafe.zip"
 with zipfile.ZipFile(bad,"w") as z:z.writestr("../escape.csv","id;x;y\n1;0;0\n")
 with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=p.chrome,headless=True,args=["--no-sandbox","--no-proxy-server"]);c=b.new_context(accept_downloads=True);page=c.new_page();l=page.locator;page.goto(url+"/grid-support?cross-scale=1");l("#lang").select_option("zh-CN")
  l("#clipFile").set_input_files(bad);page.get_by_text("Unsafe or unsupported ZIP member",exact=False).wait_for();assert l("#clipRun").is_disabled()
  l("#csvZensus").click();l("#csvX").fill("x_mp_1km");l("#csvY").fill("y_mp_1km");l("#csvID").fill("GITTER_ID_1km");l("#size").fill("1000");l("#clipBounds").fill("[4282000,3519000,4285000,3520000]");l("#clipFile").set_input_files(p.original.resolve());l("#clipConfirm").check();l("#clipRun").click();page.get_by_text("已选中 3 /",exact=False).wait_for(timeout=60000)
  with page.expect_download() as h:l("#clipReceipt").click()
  dest=out/"receipt.json";h.value.save_as(dest);r=json.loads(dest.read_text());assert r["source_sha256"]==hashlib.sha256(p.original.read_bytes()).hexdigest() and r["subset_sha256"]==hashlib.sha256(p.expected.read_bytes()).hexdigest() and r["member"] is None
  assert l("#csvScope").input_value()=="[4282,3519,4285,3520]";l("#confirm").check();l("#csvConfirmed").check();l("#run").click();l("#results").wait_for(state="visible");assert l("#count").inner_text()=="3";b.close()
 print("PASS direct 16.2 MB CSV exact original/subset hashes, unsafe ZIP reject, aligned scope auto-fill")
if __name__=="__main__":main()
