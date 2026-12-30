"""Run with python -B evaluation/generic_browser.py OUTPUT_DIRECTORY [domain ...]."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspector_bridge import Bridge, Session, Workspace
from generic_snapshot import reopen

domains = {
    "forest": ("canopy_m", "height_cm", 12, 1220, "m", "cm", "+0.20 m"),
    "land": ("cover", "class", "wood", "forest", "", "", "Literal disagreement"),
    "building": ("roof_m", "survey_ft", 14, 46, "m", "ft", "+0.0208 m"),
    "energy": ("use_kWh", "load_kWh", 0, 120, "kWh", "kWh", "+120.00 kWh"),
}


def fixture(name, side):
    domain = domains[name]
    rows = []
    for i, (x, y) in enumerate([(0,0),(2,0),(0,2),(2,2)]):
        for j in range(2 if side and i == 2 else 1):
            a, b = 10 + (x+j*.5)*.001, 50+y*.0007
            w = .0005 if side and i == 2 else .001
            ring = [[a,b],[a+w,b],[a+w,b+.0007],[a,b+.0007],[a,b]]
            props = {domain[side]: None if i == 1 else domain[side+2], "zone":str(i),
                     "<img src=x onerror=alert()>":"test"}
            if name == "energy" and side:
                props["power_MW"] = 1
            rows.append(dict(type="Feature", properties=props, geometry=dict(type="Polygon", coordinates=[ring])))
    file = out / (name+str(side)+".geojson")
    file.write_text(json.dumps(dict(type="FeatureCollection",features=rows)),encoding="utf8")
    return file


def exercise(page, name):
    a,b,_,_,u,v,expected = domains[name]
    page.goto(url+"/legacy")
    page.locator('a.generic-link[href="/generic"]').click()
    page.wait_for_url(url+"/generic")
    page.get_by_text("Choose two local polygon sources",exact=False).wait_for()
    page.set_default_timeout(4000)
    page.locator("body:not([inert])").wait_for()
    loc = page.locator
    def wait():
        page.locator("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()
    def click(key):
        loc("#"+key).click()
        wait()
    def capture(step):
        if name != "forest":
            return
        for width, height, suffix in [(1440,940,""),(390,844,"-narrow")]:
            page.set_viewport_size(dict(width=width,height=height))
            page.wait_for_timeout(120)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.evaluate("[innerWidth,...Array.from(document.querySelectorAll('*')).filter(e=>e.getBoundingClientRect().right>innerWidth).map(e=>[e.tagName,e.id,e.offsetWidth])]")
            page.screenshot(path=out/(step+suffix+".png"),full_page=True)
        page.set_viewport_size(dict(width=1440,height=940))
    def sources():
        for i in range(2):
            loc("#uploads input[type=file]").nth(i).set_input_files(fixture(name,i))
            wait()
            page.get_by_text("Open layer",exact=True).click()
            wait()
    sources()
    capture("Import")
    click("inspect")
    assert loc("#side img").count()==0
    def pair(field, unit):
        click("add")
        row=loc("#rows > details").last
        select=row.locator("select")
        select.nth(0).select_option(a)
        select.nth(1).select_option(field)
        if name == "land":
            select.nth(2).select_option("categorical")
        else:
            row.get_by_label("Primary unit",exact=True).fill(u)
            row.get_by_label("Other unit").fill(unit)
            if name == "forest":
                row.get_by_label("± primary unit").fill("0.20")
        return row
    loc("#objective").fill("Compare "+name+" observations across two inventories")
    row=pair(b,v)
    capture("Explore")
    if name=="forest":
        click("run")
        assert "mapping pending" in loc("#side").inner_text()
    def confirm(row):
        if loc("#settings").is_hidden():click("focusMap")
        row.locator("select").last.select_option("confirmed")
        if name!="land":
            row.get_by_text("Conditional comparison",exact=True).click()
            for field,value in zip(row.locator("details").last.locator("input[type=text]").all(),
                                   [name+" measurement","polygon","single observation","2026","same protocol","survey error"]):
                field.fill(value)
            row.get_by_label("Meaningful zero").check()
            row.get_by_label("I declare").check()
            row.get_by_text("Conditional comparison",exact=True).click()
    confirm(row)
    if name=="energy":
        confirm(pair("power_MW","MW"))
    click("run")
    assert expected in loc("#side").inner_text(),loc("#side").inner_text()
    if name=="forest":
        assert "Within ±0.20 m" in loc("#side").inner_text()
    if name=="land":
        assert "compatibility unverified" in loc("#side").inner_text()
    if name=="energy":
        text=loc("#side").inner_text()
        assert "undefined" in text and "incompatible units" in text
    # Select a distinct map member through the canvas hit test.
    page.wait_for_timeout(140)
    target=page.evaluate("""() => {
      const uid=view.project.snapshot.result.cases[1].members.alkis[0];
      const b=map.shapes.alkis.get(uid).bounds;
      const [x,y]=map.pixelAt((b[0]+b[2])/2,(b[1]+b[3])/2);
      return {x,y};
    }""")
    loc("#canvas").click(position=target)
    assert "missing" in loc("#side").inner_text()
    loc("#list button").first.click()
    click("locate")
    page.wait_for_timeout(120)
    loc("#canvas").click()
    assert loc("#canvas").evaluate("c=>Number(c.dataset.alkisDrawn)>0")
    click("osm")
    click("osm")
    click("fit")
    loc("#list button").nth(1).focus()
    page.keyboard.press("Enter")
    assert "missing" in loc("#side").inner_text()
    loc("#list button").nth(2).click()
    assert "non comparable geometry" in loc("#side").inner_text()
    assert not loc("#side output").count()
    loc("#list button").first.click()
    loc("#side select").select_option("Review completed")
    note="复核完成\n检查年度与样地边界"
    loc("#side textarea").fill(note)
    capture("Compare")
    click("deliver")
    capture("Deliver")
    def download(button,ext):
        with page.expect_download() as d:
            click(button)
        path=out/(name+"-"+button+ext)
        d.value.save_as(path)
        return path
    file=download("save",".json")
    record,status=reopen(file.read_text(encoding="utf8"))
    assert status=="sources unavailable"
    page.reload()
    page.locator("body:not([inert])").wait_for()
    loc("#project").set_input_files(file)
    page.locator("body:not([inert])").wait_for()
    assert "sources unavailable" in loc("#side").inner_text()
    assert not loc("#side textarea").count()
    loc("#import").click()
    sources()
    click("rebind")
    assert loc("#side textarea").input_value()==note
    click("deliver")
    md=download("markdown",".md").read_text(encoding="utf8")
    result=json.loads(download("evidence",".json").read_bytes())
    assert result["snapshot"]==record["snapshot"] and result["reviews"]==record["reviews"]
    assert result["snapshot"]["sha256"] in md and "复核完成\n    检查年度" in md
    if name=="land":
        loc("#import").click()
        loc("#uploads input[type=file]").first.set_input_files(fixture("building",0))
        wait()
        page.get_by_text("Open layer",exact=True).click()
        wait()
        loc("#rebind").click()
        page.locator("body:not([inert])").wait_for()
        assert "source mismatch" in loc("#side").inner_text() and not loc("#side textarea").count()
    if name=="forest":
        click("compare")
        if loc("#settings").is_hidden():click("focusMap")
        loc("#settings > details > summary").click()
        loc("#scope select").first.select_option("zone")
        loc("#scope input").first.fill("0")
        assert "Historical" in loc("#side").inner_text()
        click("run")
        assert loc("#side textarea").input_value()==""
        if loc("#settings").is_hidden():click("focusMap")
        loc("#rows > details > summary").first.click()
        page.get_by_label("Other unit").fill("m")
        assert "Historical" in loc("#side").inner_text()
        click("run")
        assert "mapping pending" in loc("#side").inner_text()
        for path in ("generic/preview","generic/approve","preview","approve"):
            status=page.evaluate("""async ([path,p]) => (await fetch('/api/'+path,{method:'POST',
              headers:{'Content-Type':'application/json','X-Workspace':owner},body:JSON.stringify(p)})).status""",[path,result])
            assert status==400
    print(name, "PASS", record["snapshot"]["sha256"],flush=True)


if __name__=="__main__":
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        url=server.origin
        browser=pw.chromium.launch(channel="chrome",headless=True,args=["--disable-background-networking","--no-proxy-server"])
        context=browser.new_context(viewport={"width":1440,"height":940},accept_downloads=True)
        context.route("**/*",lambda route: route.continue_() if route.request.url.startswith(url+"/") else route.abort())
        errors=[]
        page=context.new_page()
        page.on("pageerror",lambda e: errors.append(str(e)))
        try:
            for domain in sys.argv[2:] or domains:
                exercise(page,domain)
                assert not errors,errors
            assert server.session.attempted==0
        except Exception:
            print(errors,page.locator("#message").inner_text() if page.locator("#message").count() else "No active Inspector message")
            raise
        finally:
            browser.close()
            server.shutdown()
