"""Visual density and compact workflow acceptance against running offline local candidates."""
from pathlib import Path
import json,sys
from playwright.sync_api import sync_playwright

METRICS="""() => {
 let count=0; const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 while(w.nextNode()) {const n=w.currentNode,e=n.parentElement;if(!n.textContent.trim()||!e)continue;
 if(e.closest('script,style,option, [hidden]'))continue;
 const closed=e.closest('details:not([open])');if(closed&&!e.closest('summary'))continue;
 if(!e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))continue;
 let r=document.createRange();r.selectNodeContents(n);
 if([...r.getClientRects()].some(b=>{let l=0,t=0,h=innerHeight,x=innerWidth;for(let p=e;p;p=p.parentElement){let s=getComputedStyle(p),q=p.getBoundingClientRect();if(/auto|scroll|hidden|clip/.test(s.overflowY)){t=Math.max(t,q.top);h=Math.min(h,q.bottom)}if(/auto|scroll|hidden|clip/.test(s.overflowX)){l=Math.max(l,q.left);x=Math.min(x,q.right)}}return b.width>0&&b.height>0&&b.bottom>t&&b.top<h&&b.right>l&&b.left<x;}))count+=n.textContent.trim().length;
 }
 const c=document.querySelector('canvas'),m=c.getBoundingClientRect();let result=document.querySelector('#results');return {viewport:[innerWidth,innerHeight],bodyHeight:document.body.scrollHeight,visibleTextNodeChars:count,mapTop:Math.round(m.top),mapWidth:Math.round(m.width),mapVisible:c.checkVisibility(),resultVisible:!!result&&result.checkVisibility(),overflow:document.documentElement.scrollWidth>innerWidth};
}"""

def main():
 out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True);old=sys.argv[2];new=sys.argv[3];report={}
 with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True)
    for tag,origin in [('before',old),('after',new)]:
        ctx=browser.new_context(viewport={'width':1500,'height':1000});errors=[];external=[]
        ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else (external.append(route.request.url),route.abort()))
        page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));report[tag]={}
        for path in ['generic','point-review','area-allocation','attribute-transfer']:
            page.goto(origin+'/'+path);page.wait_for_load_state('networkidle');page.screenshot(path=str(out/f'{tag}-{path}-initial.png'));report[tag][path]=page.evaluate(METRICS)
            if tag=='after':
                assert not report[tag][path]['overflow']
                l=page.locator
                if path!='generic':
                    # Keyboard-operable method details; risk statement stays visible when collapsed.
                    assert l('.intro .notice').is_visible();d=l('details.compact-method').first;d.locator('summary').focus();page.keyboard.press('Enter');assert d.evaluate('e=>e.open');page.screenshot(path=str(out/f'after-{path}-method.png'));page.keyboard.press('Enter');assert not d.evaluate('e=>e.open')
                    demo=l('#demo');assert demo.bounding_box()['y']<1000
                    demo.click();l('#results').wait_for(state='visible');page.screenshot(path=str(out/f'after-{path}-synthetic.png'))
                    a=l('.map-panel').bounding_box();b=l('#results').bounding_box();assert b['x']>=a['x']+a['width']-3
                    l('#lang').select_option('zh-CN');assert l('.intro .notice').is_visible();page.screenshot(path=str(out/f'after-{path}-synthetic-zh.png'))
                    l('#lang').select_option('en');
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');page.set_viewport_size({'width':1500,'height':1000})
        assert not errors,errors;assert not external,external
        ctx.close()
    browser.close()
 (out/'compact-layout-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()