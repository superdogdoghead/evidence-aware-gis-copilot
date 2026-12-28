"""Actual area project save/rebind acceptance, using official local Census sample."""
import json, os, socket, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def main():
    out=Path(sys.argv[1]).resolve(); data=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env={**os.environ,"PROJ_NETWORK":"OFF","TEMP":str(out),"TMP":str(out),"PYTHONUTF8":"1"}
    for key in ("DEEPSEEK_API_KEY","GEMINI_API_KEY","MINIMAX_API_KEY"):env.pop(key,None)
    log=(out/"area-project-server.log").open("w",encoding="utf-8")
    server=subprocess.Popen([sys.executable,"-B","server.py","--inspector","--port",str(port),"--budget","0"],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    results={}
    try:
        for i in range(50):
            try:
                with urlopen(url+"/area-allocation",timeout=1) as r:assert r.status==200
                break
            except OSError:time.sleep(.25)
        else:raise RuntimeError("Server did not start")
        requests=[];errors=[]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome",headless=True)
            ctx=browser.new_context(viewport={"width":1500,"height":1080},accept_downloads=True)
            def page():
                p=ctx.new_page()
                p.on("pageerror",lambda e:errors.append(str(e)))
                p.on("request",lambda req:requests.append(req.url) if not req.url.startswith(url+"/") else None)
                p.on("dialog",lambda d:d.accept())
                p.goto(url+"/area-allocation")
                return p
            def download(p,selector):
                with p.expect_download() as dl:p.locator(selector).click()
                return Path(dl.value.path()).read_bytes()
            def select_project(p,raw,name="project.json"):
                p.locator("#projectPanel").evaluate("(el)=>el.open=true")
                p.locator("#project").set_input_files({"name":name,"mimeType":"application/json","buffer":raw})
                p.locator("#projectActions").wait_for(state="visible")
                assert not p.locator("#results").is_visible()
                assert p.locator("#jsonExport").is_disabled() and p.locator("#csvExport").is_disabled()
                assert not p.locator("#confirm").is_checked() and p.locator("#verifyProject").is_disabled()
            def bind(p,source,target):
                p.locator("#source").set_input_files(source)
                p.locator("#target").wait_for(state="visible")
                p.wait_for_function("() => !document.getElementById('target').disabled")
                p.locator("#target").set_input_files(target)
                p.wait_for_function("() => !document.getElementById('source').disabled")
                assert p.locator("#field").input_value()=="POP100"
                assert not p.locator("#confirm").is_checked()
                p.locator("#confirm").check()
                assert p.locator("#verifyProject").is_enabled()
            def verify(p,ok):
                p.locator("#verifyProject").click()
                if ok:
                    p.locator("#results").wait_for(state="visible")
                    assert not p.locator("#projectActions").is_visible()
                else:
                    p.locator("#projectStatus.error").wait_for(state="visible")
                    assert not p.locator("#results").is_visible()
                    assert p.locator("#jsonExport").is_disabled() and p.locator("#saveProject").is_disabled()
            source=data/"census-tracts.geojson";target=data/"voting-districts.geojson"
            p=page();p.locator("#lang").select_option("zh-CN")
            p.locator("#source").set_input_files(source)
            p.wait_for_function("() => !document.getElementById('target').disabled")
            p.locator("#target").set_input_files(target)
            p.wait_for_function("() => !document.getElementById('source').disabled")
            p.locator("#field").select_option("POP100")
            p.locator("#confirm").check();p.locator("#analyze").click();p.locator("#results").wait_for(state="visible")
            p.locator("#filter").select_option("residual")
            note="官方2020人口统计；确认未覆盖部分必须保留。"
            p.locator("#detail textarea").fill(note)
            selected=p.locator("#caseList button.active").get_attribute("data-source-key")
            p.locator("#targets button").first.click()
            target_selected=p.locator("#targets button[aria-pressed=true]").get_attribute("data-target-key")
            original_csv=download(p,"#csvExport")
            original_evidence=json.loads(download(p,"#jsonExport"))
            manifest_bytes=download(p,"#saveProject"); manifest=json.loads(manifest_bytes)
            assert manifest["schema"]=="gis-review-project/1" and manifest["mode"]=="area"
            assert manifest["config"]["field"]=="POP100" and manifest["review_notes"][selected]==note
            assert manifest["ui"]=={"filter":"residual","selected":selected,"secondary":target_selected}
            assert "source_collection" not in manifest and "target_collection" not in manifest
            assert "FeatureCollection" not in manifest_bytes.decode("utf-8")
            (out/"area-project.json").write_bytes(manifest_bytes)
            # New independent tab, renamed same source bytes proves filename is not identity.
            q=page();select_project(q,manifest_bytes)
            q.screenshot(path=str(out/"01-area-rebind-zh.png"),full_page=True)
            renamed={"name":"renamed-source.geojson","mimeType":"application/geo+json","buffer":source.read_bytes()}
            bind(q,renamed,target);verify(q,True)
            assert q.locator("#filter").input_value()=="residual"
            assert q.locator("#targets button[aria-pressed=true]").get_attribute("data-target-key")==target_selected
            assert download(q,"#csvExport")==original_csv
            reopened=json.loads(download(q,"#jsonExport"))
            assert reopened==original_evidence
            q.screenshot(path=str(out/"02-area-reopened-zh.png"),full_page=True)
            q.locator("#lang").select_option("en")
            # Verify wrong source total cannot leave old result current; prior result stays historical.
            select_project(q,manifest_bytes)
            altered=json.loads(source.read_text(encoding="utf-8"));altered["features"][0]["properties"]["POP100"]+=1
            changed={"name":"census-tracts.geojson","mimeType":"application/geo+json","buffer":json.dumps(altered).encode("utf-8")}
            bind(q,changed,target);verify(q,False)
            assert q.locator("#binding").is_visible() and "Historical" in q.locator("#bindingTitle").inner_text()
            q.screenshot(path=str(out/"03-area-blocked-en.png"),full_page=True)
            bind(q,source,target);verify(q,True)
            assert download(q,"#csvExport")==original_csv
            # Manifest notes tampered but seal unchanged; never visibly restore malicious content.
            tampered=json.loads(manifest_bytes);tampered["review_notes"][selected]="UNVERIFIED-TAMPER"
            select_project(q,json.dumps(tampered,ensure_ascii=False).encode("utf-8"))
            bind(q,source,target);verify(q,False)
            assert not q.locator("#detail textarea").is_visible()
            assert "UNVERIFIED-TAMPER" not in q.locator("body").inner_text()
            q.locator("#cancelProject").click()
            assert not q.locator("#results").is_visible() and q.locator("#analyze").is_enabled()
            q.locator("#confirm").check();q.locator("#analyze").click();q.locator("#results").wait_for(state="visible")
            assert json.loads(download(q,"#jsonExport"))["review_notes"][selected]==note
            # Invalid UTF-8 or wrong-mode project never leaves evidence current; a pending old draft is cleared.
            q.locator("#projectPanel").evaluate("(el)=>el.open=true")
            q.locator("#project").set_input_files({"name":"broken.json","mimeType":"application/json","buffer":b"\xff"})
            q.locator("#projectStatus.error").wait_for(state="visible")
            assert not q.locator("#results").is_visible() and q.locator("#jsonExport").is_disabled()
            select_project(q,manifest_bytes)
            wrong=json.loads(manifest_bytes);wrong["mode"]="point"
            q.locator("#project").set_input_files({"name":"wrong.json","mimeType":"application/json","buffer":json.dumps(wrong).encode("utf-8")})
            q.locator("#projectStatus.error").wait_for(state="visible")
            assert not q.locator("#projectActions").is_visible() and q.locator("#saveProject").is_disabled()
            select_project(q,manifest_bytes);bind(q,source,target);verify(q,True)
            assert download(q,"#csvExport")==original_csv
            # Synthetic project uses fixed demo only after explicit additive confirmation.
            s=page();s.locator("#demo").click();s.locator("#results").wait_for(state="visible")
            s.locator("#detail textarea").fill("synthetic note")
            synthetic_manifest=download(s,"#saveProject");synthetic_csv=download(s,"#csvExport")
            assert json.loads(synthetic_manifest)["source_mode"]=="synthetic"
            st=page();select_project(st,synthetic_manifest)
            assert st.locator("#source").is_disabled() and st.locator("#target").is_disabled()
            st.locator("#confirm").check();verify(st,True)
            assert download(st,"#csvExport")==synthetic_csv
            assert st.locator("#detail textarea").input_value()=="synthetic note"
            assert not errors,errors
            assert not requests,requests
            browser.close()
        results={"status":"PASS","audit_sha256":manifest["audit_sha256"],"project_sha256":manifest["sha256"],
                 "real_source_count":len(original_evidence["result"]["sources"]),"real_target_count":len(original_evidence["result"]["targets"]),
                 "real_csv_byte_equal":True,"note_and_filter_and_secondary_selection_restored":True,
                 "wrong_source_rejected":True,"tampered_note_rejected":True,"synthetic_reopened":True,"external_requests":len(requests)}
        (out/"area-project-report.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
        print(json.dumps(results,indent=2))
    finally:
        server.terminate();server.wait(timeout=10);log.close()

if __name__=="__main__":main()
