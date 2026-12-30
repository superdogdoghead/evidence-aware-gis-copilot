"""Browser acceptance for the implemented task catalog and non-destructive navigation."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve

ROOT=Path(__file__).resolve().parents[1]
ROUTES={"polygon":"/generic", "point":"/point-review?guided=1", "attribute":"/attribute-transfer",
        "grid":"/grid-support", "allocation":"/area-allocation", "weighted":"/ancillary-area", "raster":"/raster-zonal"}
GUIDED=["/point-review?guided=1","/grid-support?workflow=1","/grid-support?cross-scale=1","/scenario-comparison","/interval-diagnostics"]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--chromium",type=Path,required=True)
    args=parser.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    errors=[];external=[];sizes={};destinations={}
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(args.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        def context(width=1600, height=1000):
            ctx=browser.new_context(viewport={"width":width,"height":height})
            def route(r):
                if r.request.url.startswith(url+"/"):r.continue_()
                else:external.append(r.request.url);r.abort()
            ctx.route("**/*",route)
            ctx.on("page",lambda page:page.on("pageerror",lambda e:errors.append(str(e))))
            return ctx
        def size(page,label):
            info=page.evaluate("()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})")
            assert info["scrollWidth"]<=info["width"]+1,(label,info)
            sizes[label]=info
        for width,lang in ((1600,"en"),(1600,"zh-CN"),(390,"en"),(390,"zh-CN")):
            ctx=context(width,1000 if width>500 else 844);page=ctx.new_page()
            page.goto(url+"/home");page.wait_for_load_state("networkidle")
            page.locator("#lang").select_option(lang)
            assert page.locator("html").get_attribute("lang")==lang
            assert page.locator(".tool-card:visible").count()==7 and page.locator(".guided-card:visible").count()==5
            assert page.locator("[data-t]").evaluate_all("(els)=>els.every(e=>e.textContent.trim().length>0)")
            if lang=="zh-CN":
                assert page.get_by_text("你想用空间数据解决什么问题？",exact=True).is_visible()
                assert page.get_by_text("格网重建",exact=False).count()>0
            else:
                assert page.get_by_text("What do you need to do with your spatial data?",exact=True).is_visible()
                assert page.locator(".card-name").evaluate_all("(els)=>els.every(e=>!/[\u4e00-\u9fff]/.test(e.textContent))")
            for f,count in (("quality",3),("transfer",3),("aggregate",4),("all",7)):
                page.locator(f'[data-filter="{f}"]').click()
                assert page.locator(".tool-card:visible").count()==count
                assert page.locator("#visibleCount").inner_text()==f"{count} / 7"
            page.reload();page.wait_for_load_state("networkidle")
            assert page.locator("#lang").input_value()==lang
            size(page,f"{width}-{lang}")
            page.screenshot(path=out/f"catalog-{width}-{lang}.png",full_page=True)
            ctx.close()
        for mode,route in (*ROUTES.items(),("point-expert","/point-review"),("point-guide","/point-review?guided=1"),("grid-guide","/grid-support?workflow=1"),("cross-guide","/grid-support?cross-scale=1"),("scenario-guide","/scenario-comparison"),("interval-guide","/interval-diagnostics")):
            ctx=context();page=ctx.new_page();page.goto(url+"/home");page.wait_for_load_state("networkidle")
            if mode not in ("point-guide","grid-guide","cross-guide","scenario-guide","interval-guide"):
                target="point" if mode=="point-expert" else mode
                page.locator(f'.tool-trigger[data-open="{target}"]').click()
                assert page.locator(f'#detail-{target}').is_visible()
            if mode=="point-expert": link=page.locator('.tool-card[data-mode="point"] a[href="/point-review"]')
            elif mode=="point-guide":link=page.locator('.guided-card[data-task="guided-point"]')
            elif mode=="grid-guide":link=page.locator('.guided-card[data-task="guided-grid"]')
            elif mode=="cross-guide":link=page.locator('.guided-card[data-task="guided-cross-scale"]')
            elif mode=="scenario-guide":link=page.locator('.guided-card[data-task="guided-scenario"]')
            elif mode=="interval-guide":link=page.locator('.guided-card[data-task="guided-interval"]')
            else:link=page.locator(f'#detail-{mode} a[href="{route}"]').first
            link.click();page.wait_for_load_state("networkidle")
            assert page.url==url+route,(mode,page.url)
            assert page.locator("header a[data-catalog-home]").count()==1
            language=page.locator("#language" if mode=="polygon" else "#lang")
            language.select_option("zh-CN")
            assert page.locator("header a[data-catalog-home]").inner_text()=="全部功能 ↗"
            with page.expect_popup() as popup:page.locator("header a[data-catalog-home]").click()
            home=popup.value;home.wait_for_load_state("networkidle")
            assert home.url==url+"/home" and home.locator("html").get_attribute("lang")=="zh-CN"
            assert page.url==url+route
            destinations[mode]=route
            ctx.close()
        # Generic welcome remains the previous starting point for the polygon analyzer.
        ctx=context();page=ctx.new_page();page.goto(url+"/generic");page.wait_for_load_state("networkidle")
        assert page.locator("#startImport").is_visible() and page.locator("#demo").is_visible() and page.locator("#gridWorkflowEntry").is_visible()
        with page.expect_popup() as popup:page.locator("#catalogEntry").click()
        home=popup.value;home.wait_for_load_state("networkidle");assert home.url==url+"/home"
        ctx.close()
        browser.close()
    assert not errors and not external,(errors,external)
    result={"all_modes":len(ROUTES),"guided_links":GUIDED,"destination_routes":destinations,"viewport":sizes,"filter_counts":{"quality":3,"transfer":3,"aggregate":4,"all":7},"external_requests":external,"browser_errors":errors,"old_generic_controls_preserved":True}
    (out/"report.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
