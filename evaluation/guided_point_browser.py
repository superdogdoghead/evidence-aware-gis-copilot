"""Compare expert and guided paths in real Chromium, including audit and delivery binding.

Usage: python evaluation/guided_point_browser.py OUT PUBLIC_SAMPLE_DIR --baseline SOURCE_CHECKOUT --chromium CHROME_BINARY
No personal data or API is used; output screenshots and downloads stay local.
"""
import argparse
import contextlib
import csv
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import statistics
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def sha(file):return hashlib.sha256(file.read_bytes()).hexdigest()

@contextlib.contextmanager
def serve(root,out):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    env={**os.environ,'PROJ_NETWORK':'OFF','TMPDIR':str(out),'TEMP':str(out),'TMP':str(out)}
    for key in ('DEEPSEEK_API_KEY','GEMINI_API_KEY','MINIMAX_API_KEY'):env.pop(key,None)
    with (out/('server-'+str(port)+'.log')).open('wb') as log:
        process=subprocess.Popen([sys.executable,'-B','server.py','--inspector','--port',str(port),'--budget','0'],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            for i in range(100):
                try:
                    with urlopen(url+'/point-review',timeout=.5) as r:
                        if r.status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Loopback server unavailable')
            yield url
        finally:
            process.terminate();process.wait(timeout=15)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path);p.add_argument('samples',type=Path);p.add_argument('--baseline',required=True,type=Path);p.add_argument('--chromium',required=True,type=Path);a=p.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True); samples=a.samples.resolve();points=samples/'osm-tagged-points.geojson';polygons=samples/'nyc-primary.geojson'
    expected={points.name:'7d8aa8aa9e83d71262b0cc32fe119363470140bca740a34bf1b4ea31f78a0335',polygons.name:'cbf786379f42efd2143c4cbb0d11bcb4c270a6808ff68b3ef3517b4ddb11e7c6'}
    assert {f.name:sha(f) for f in (points,polygons)}==expected
    all_errors=[];external=[];runs=[];outputs={}
    with serve(a.baseline.resolve(),out) as baseurl,serve(ROOT,out) as newurl,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=str(a.chromium.resolve()),headless=True,args=['--disable-background-networking','--no-proxy-server'])
        def start(url,route,viewport):
            ctx=browser.new_context(viewport=viewport,accept_downloads=True)
            def req(r):
                if r.request.url.startswith(url+'/'):r.continue_()
                else:external.append(r.request.url);r.abort()
            ctx.route('**/*',req);page=ctx.new_page();page.on('pageerror',lambda e:all_errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.goto(url+route);page.wait_for_load_state('networkidle');return ctx,page
        def download(page,button,dest):
            with page.expect_download() as h:page.locator('#'+button).click()
            h.value.save_as(dest);return dest
        def wait_current(l):
            l('#results').wait_for(state='visible');assert l('#jsonExport').is_enabled()
        def pair(l,files=(polygons,points)):
            l('#guidedFiles').set_input_files(list(files));l('#guidedCards').wait_for(state='visible');assert l('#guidedCards').inner_text()
        try:
            navctx,navpage=start(newurl,'/generic',{'width':1600,'height':1000})
            try:
                with navctx.expect_page() as opened:navpage.locator('a[href="/point-review?guided=1"]').click()
                entered=opened.value;entered.wait_for_load_state('networkidle');assert entered.locator('#guidedFiles').is_visible();assert entered.locator('#points').is_hidden();assert entered.locator('#analyze').is_disabled()
            finally:navctx.close()
            for index in range(3):
                # Alternating order minimizes warm-cache bias. Counts are semantic user actions, not raw clicks.
                for guided in ([False,True] if index%2==0 else [True,False]):
                    mode='guided' if guided else 'expert';url=newurl if guided else baseurl;ctx,page=start(url,'/point-review?guided=1' if guided else '/point-review',{'width':1600,'height':1000});l=page.locator
                    try:
                        intents=[];t=time.perf_counter()
                        if guided:
                            assert l('#semantics').input_value()=='' and l('#analyze').is_disabled();pair(l);intents.append('select_two_files_once');assert l('#analyze').is_disabled();assert l('#radius').input_value()=='0';text=l('#guidedCards').inner_text();assert '102' in text and '39' in text and '4326' in text and points.name in text and polygons.name in text
                            if index==0:page.screenshot(path=out/'guided-preflight-en.png')
                        else:
                            l('#points').set_input_files(points);intents.append('select_point_file');l('#polygons').set_input_files(polygons);intents.append('select_polygon_file')
                        l('#semantics').select_option('representative');intents.append('declare_representative');assert l('#analyze').is_enabled();l('#analyze').click();intents.append('run_exact_relation');wait_current(l);elapsed=time.perf_counter()-t
                        form={'mode':mode,'trial':index+1,'setup_to_current_seconds':elapsed,'setup_intents':intents,'default_radius_m':0}
                        # Identical human review and full delivery after setup.
                        l('#detail textarea').fill('Review candidate only, not identity.');l('#faces button').first.click();l('#filter').select_option('all')
                        d=out/f'{mode}-{index+1}';d.mkdir(exist_ok=True)
                        evidence=download(page,'jsonExport',d/'evidence.json');csvf=download(page,'csvExport',d/'candidates.csv');gpkg=download(page,'gpkgExport',d/'review.gpkg');project=download(page,'projectSave',d/'review.project.json')
                        x=json.loads(evidence.read_text());r=x['result'];assert r['counts']['points_total']==102 and r['counts']['polygons_total']==39 and r['counts']['interior_unique']==47 and r['counts']['no_candidate']==55
                        with sqlite3.connect(gpkg) as c:
                            assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
                            tables=[row[0] for row in c.execute('SELECT table_name FROM gpkg_contents ORDER BY table_name')];business={t:c.execute('SELECT * FROM "'+t+'" ORDER BY 1').fetchall() for t in tables}
                            # SQLite summary rowids have no relationship semantics; an independent
                            # process may enumerate metadata keys in a different order. Compare
                            # typed section/key/value tuples rather than surrogate insertion IDs.
                            business['export_summary']=c.execute('SELECT section,key,value_type,value_json,integer_value,real_value,text_value,audit_sha256 FROM export_summary ORDER BY section,key').fetchall()
                        outputs[(index,mode)]={'evidence':evidence.read_bytes(),'csv':csvf.read_bytes(),'business':business,'sha':r['sha256']}
                        form.update(audit_sha256=r['sha256'],counts=r['counts'],delivery_intents=['note','select_polygon','set_filter','download_json','download_csv','download_gpkg','save_project']);runs.append(form)
                        if guided and index==0:
                            page.screenshot(path=out/'guided-current-en.png');page.reload();l('#projectTools summary').click();l('#projectFile').set_input_files(project);l('#cancelProject').wait_for(state='visible');l('#points').set_input_files(points);l('#polygons').set_input_files(polygons);l('#verifyProject').click();wait_current(l);assert download(page,'jsonExport',d/'reopened.json').read_bytes()==evidence.read_bytes();assert download(page,'csvExport',d/'reopened.csv').read_bytes()==csvf.read_bytes();page.screenshot(path=out/'guided-verified-reopen.png')
                    finally:ctx.close()
                assert outputs[(index,'expert')]==outputs[(index,'guided')],f'evidence divergence at trial {index+1}'
            ctx,page=start(newurl,'/point-review?guided=1',{'width':390,'height':844});l=page.locator
            try:
                l('#lang').select_option('zh-CN')
                bom=out/'bom.geojson';bom.write_bytes(b'\xef\xbb\xbf'+points.read_bytes());bad=out/'bad-utf8.geojson';bad.write_bytes(b'\xff'+points.read_bytes())
                for invalid in [bom,bad]:
                    l('#guidedFiles').set_input_files([invalid,polygons]);l('#guidedStatus.error').wait_for();assert l('#guidedCards').is_hidden() and l('#analyze').is_disabled()
                pair(l);assert '点' in l('#guidedCards').inner_text() and not l('#analyze').is_enabled();assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');page.screenshot(path=out/'guided-mobile-zh.png');l('#semantics').select_option('grid_centroid');assert l('#analyze').is_disabled();assert '网格' in l('#guidedSemanticsHint').inner_text() or '格网' in l('#guidedSemanticsHint').inner_text()
                l('#semantics').select_option('representative');l('#analyze').click();wait_current(l);l('#detail textarea').fill('Historical note must not silently disappear.');old=page.evaluate('result.sha256');l('#guidedFiles').set_input_files([points,points]);l('#guidedStatus.error').wait_for();assert l('#jsonExport').is_disabled() and not l('#results').is_visible();assert page.evaluate('result.sha256')==old;pair(l);assert l('#semantics').input_value()=='' and l('#jsonExport').is_disabled();l('#semantics').select_option('representative');l('#analyze').click();wait_current(l);assert page.evaluate('result.sha256')==old;assert 'Historical note' in str(page.evaluate('notes'))
                l('#guidedAdvanced summary').click();l('#radius').fill('25');assert l('#jsonExport').is_disabled();l('#analyze').click();wait_current(l);d=out/'guided-radius25.json';x=json.loads(download(page,'jsonExport',d).read_text());assert x['result']['counts']['interior_unique']==47 and x['result']['counts']['nearest_candidate']==14 and x['result']['counts']['no_candidate']==41
                l('#guidedCancel').click();assert l('#jsonExport').is_disabled();page.screenshot(path=out/'guided-cancel-zh.png')
            finally:ctx.close()
            assert not external and not all_errors,(external,all_errors)
        finally:browser.close()
    report={'inputs_sha256':expected,'runs':runs,'median_seconds':{m:statistics.median(r['setup_to_current_seconds'] for r in runs if r['mode']==m) for m in ['expert','guided']},'common_audit_and_deliverables':True,'historical_lock_and_grid_block':True,'verified_reopen_json_csv':True,'mobile_390px_zh':True,'generic_task_entry':True,'bom_and_invalid_utf8_blocked':True,'external_requests':external,'browser_errors':all_errors,'timing_scope':'Automated browser setup through current audit; server/browser start, user thinking, review and delivery excluded. Not a human-efficiency measure.'};(out/'guided-browser-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=='__main__':main()
