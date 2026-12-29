"""Desktop hover, mobile touch, keyboard/modal navigation, language and layout acceptance."""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from guided_point_browser import serve
from catalog_browser import ROUTES
ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--chromium",type=Path,required=True)
    args=parser.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    external=[];errors=[];results=[]
    with serve(ROOT,out) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(args.chromium),headless=True,args=["--no-sandbox","--disable-background-networking","--no-proxy-server"])
        for lang in ("en","zh-CN"):
            for width in (1600,390):
                mobile=width==390
                ctx=browser.new_context(viewport={"width":width,"height":844 if mobile else 1000},has_touch=mobile,is_mobile=mobile,device_scale_factor=1)
                ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else (external.append(r.request.url),r.abort()))
                page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(url+"/home");page.wait_for_load_state("networkidle");page.locator("#lang").select_option(lang)
                assert page.locator(".tool-trigger:visible").count()==7 and page.locator(".guided-card:visible").count()==3
                assert page.locator(".tool-detail:visible").count()==0
                assert page.locator(".boundary-body").is_hidden()
                assert page.locator(".tool-card").evaluate_all("(els)=>els.every(e=>e.querySelector('.tool-trigger').innerText.length<100)")
                assert page.locator("[data-t]").evaluate_all("(els)=>els.every(e=>e.textContent.trim() && e.textContent.trim()!=='undefined')")
                def nooverflow():
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                nooverflow()
                page.screenshot(path=out/f"default-{width}-{lang}.png",full_page=True)
                for mode,route in ROUTES.items():
                    trigger=page.locator(f'[data-open="{mode}"]');modal=page.locator(f'#detail-{mode}')
                    trigger.scroll_into_view_if_needed()
                    if not mobile:
                        old=trigger.bounding_box()
                        neighbor=page.locator(".tool-card").evaluate_all("(els)=>els.map(e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]})")
                        trigger.hover();page.wait_for_timeout(225)
                        new=trigger.bounding_box()
                        assert new["width"]>old["width"] and new["height"]>old["height"],(mode,old,new)
                        assert page.locator(".tool-card").evaluate_all("(els)=>els.map(e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]})")==neighbor
                        # Transformed card must remain separate from every neighbor.
                        assert page.locator(".tool-trigger").evaluate_all("(els)=>els.every((e,i)=>els.every((f,j)=>i===j||!((r=>{let q=f.getBoundingClientRect();return r.left<q.right&&r.right>q.left&&r.top<q.bottom&&r.bottom>q.top})(e.getBoundingClientRect()))))")
                        if mode=="polygon":page.screenshot(path=out/f"hover-{lang}.png")
                        trigger.click()
                    else:trigger.tap()
                    assert modal.is_visible() and modal.locator("ul li").count()==3
                    assert modal.locator(".io p").count()==2 and modal.locator(".limit").is_visible()
                    assert modal.locator(f'a.open[href="{route}"]').is_visible()
                    assert page.evaluate("document.activeElement.matches('[data-close]')")
                    nooverflow()
                    if mode in ("polygon","grid"):page.screenshot(path=out/f"detail-{width}-{lang}-{mode}.png")
                    if mobile:modal.locator("[data-close]").tap()
                    else:page.keyboard.press("Escape")
                    modal.wait_for(state="hidden");page.wait_for_timeout(50)
                    assert trigger.evaluate("e=>document.activeElement===e")
                # Keyboard activation and native focus trap on desktop.
                trigger=page.locator('[data-open="point"]');trigger.focus();page.keyboard.press("Enter")
                assert page.locator("#detail-point").is_visible()
                for _ in range(8):
                    page.keyboard.press("Tab")
                    assert page.evaluate("document.activeElement.closest('#detail-point')!==null")
                page.keyboard.press("Escape");assert page.locator("#detail-point").is_hidden()
                assert trigger.evaluate("e=>document.activeElement===e")
                page.locator('[data-filter="aggregate"]').click();assert page.locator(".tool-trigger:visible").count()==4
                page.locator('[data-filter="all"]').click();assert page.locator(".tool-trigger:visible").count()==7
                results.append({"language":lang,"width":width,"seven_details":True,"hover":not mobile,"keyboard":True,"overflow":False})
                ctx.close()
        ctx=browser.new_context(reduced_motion="reduce");page=ctx.new_page();page.goto(url+"/home")
        t=page.locator('[data-open="polygon"]');t.hover();assert t.evaluate("e=>getComputedStyle(e).transform")== "none"
        assert t.evaluate("e=>getComputedStyle(e).transitionDuration")=="0s";ctx.close();browser.close()
    assert not errors and not external,(errors,external)
    report={"results":results,"reduced_motion":True,"external_requests":external,"errors":errors}
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report,indent=2))
if __name__=="__main__":main()
