"""Actual local browser check: shared language across three evidence modes."""
import os,subprocess,sys,time,json
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
    out=Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"TEMP":str(out),"TMP":str(out),"PROJ_NETWORK":"OFF","PYTHONUTF8":"1"}
    for k in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(k,None)
    log=(out/"language-server.log").open("w",encoding="utf8");port=8796;url=f"http://127.0.0.1:{port}"
    server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    requests=[]
    try:
        for i in range(50):
            try:
                with urlopen(url+"/generic",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Server did not start")
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            ctx=browser.new_context();ctx.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
            pg=ctx.new_page();pg.goto(url+"/generic");assert pg.locator("#language").input_value()=="en"
            pg.locator("#language").select_option("zh-CN")
            with ctx.expect_page() as x:pg.locator('a[href="/point-review"]').click()
            pp=x.value;pp.wait_for_load_state();assert pp.locator("#lang").input_value()=="zh-CN"
            pp.locator("#lang").select_option("en")
            with ctx.expect_page() as x:pp.locator('a[href="/area-allocation"]').first.click()
            ar=x.value;ar.wait_for_load_state();assert ar.locator("#lang").input_value()=="en"
            ar.locator("#lang").select_option("zh-CN");ar.reload();assert ar.locator("#lang").input_value()=="zh-CN"
            ar.goto(url+"/generic");assert ar.locator("#language").input_value()=="zh-CN"
            legacy=browser.new_context();legacy.add_init_script("if (!localStorage.getItem('gis-copilot-language')) localStorage.setItem('gis-point-language','zh-CN')")
            q=legacy.new_page();q.goto(url+"/generic");assert q.locator("#language").input_value()=="zh-CN"
            q.goto(url+"/area-allocation");assert q.locator("#lang").input_value()=="zh-CN"
            assert not requests,requests
            browser.close()
        report={"generic_to_point":True,"point_to_area":True,"area_to_generic":True,"reload_and_legacy_migration":True,"external_requests":len(requests)}
        (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8");print(json.dumps(report,indent=2))
    finally:server.terminate();server.wait(timeout=10);log.close()
if __name__=="__main__":main()
