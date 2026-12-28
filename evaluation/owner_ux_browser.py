"""Owner-UX acceptance through real browser controls. Use public polygon pair or synthetic fixture.

Usage: python -B evaluation/owner_ux_browser.py OUTPUT [--real-data PRIMARY.geojson COMPARISON.geojson]
GIS_BROWSER_EXECUTABLE selects an installed Chromium binary instead of Chrome.
"""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inspector_bridge import Bridge,Session,Workspace
from evaluation.g41_browser import make_synthetic_suite
from evaluation.g52_browser import make_synthetic_preflight_suite
from evaluation.review_workflow_browser import independent_counts


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('out',type=Path);parser.add_argument('--real-data',nargs=2,type=Path);args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server,sync_playwright() as pw:
        (synthetic_p,synthetic_c),_=make_synthetic_suite(Path(folder));*_,aoi=make_synthetic_preflight_suite(Path(folder))
        primary,comparison=args.real_data or (synthetic_p,synthetic_c)
        Thread(target=server.serve_forever,daemon=True).start()
        executable=os.getenv('GIS_BROWSER_EXECUTABLE');browser=pw.chromium.launch(**({'executable_path':executable} if executable else {'channel':'chrome'}),headless=True,args=['--disable-background-networking','--no-proxy-server'])
        context=browser.new_context(viewport={'width':1440,'height':940},accept_downloads=True)
        context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(server.origin+'/') else route.abort())
        page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));loc=page.locator
        def wait_ok():
            loc('body:not([inert])').wait_for();assert not loc('#message.warn').count(),loc('#message').inner_text()
        def lang(value):
            loc('#language').select_option(value);assert loc('html').get_attribute('lang')==value
        def download(button,name):
            with page.expect_download() as save:
                loc('#'+button).click();wait_ok()
            dest=args.out/name;save.value.save_as(dest);return dest
        def chooser(trigger,path,allow_historical=False):
            with page.expect_file_chooser() as pending:trigger()
            pending.value.set_files(path)
            if allow_historical:loc('body:not([inert])').wait_for()
            else:wait_ok()
        def screenshot(name):page.wait_for_timeout(120);page.screenshot(path=args.out/name)
        try:
            page.goto(server.origin+'/generic');page.get_by_text('Choose two local polygon sources',exact=False).wait_for()
            assert 'Can these two spatial datasets support the same analysis?' in loc('#welcome').inner_text()
            explanation=loc('#side details').nth(2)
            assert not explanation.evaluate('(el)=>el.open')
            explanation.locator('summary').focus();page.keyboard.press('Enter')
            assert 'QGIS, scripts and Codex can perform these calculations' in loc('#side').inner_text()
            page.keyboard.press('Enter');assert not explanation.evaluate('(el)=>el.open')
            assert 'synthetic example (no files)' in loc('#demo').inner_text()
            assert loc('#uploads .file-button').all_inner_texts()==['Choose file…','Choose file…']
            assert loc('#uploads .file-name').all_inner_texts()==['No file selected','No file selected']
            assert loc('#uploads input[type=file]').first.get_attribute('aria-label')=='Choose primary file'
            assert page.evaluate("document.querySelector('#uploads input[type=file]').getBoundingClientRect().width")<=2
            assert page.evaluate("getComputedStyle(document.querySelector('#uploads input[type=file]')).opacity")=="0"
            screenshot('01-home-en.png');lang('zh-CN');assert '这两份空间数据，能否支撑同一项分析？' in loc('#welcome').inner_text()
            assert loc('#uploads .file-button').all_inner_texts()==['选择文件…','选择文件…']
            assert loc('#uploads .file-name').all_inner_texts()==['未选择文件','未选择文件'];screenshot('02-home-zh.png');lang('en')
            # CTA opens the actual chooser. File name is the raw source name, not a translation.
            chooser(lambda:loc('#startImport').click(),primary)
            assert loc('#uploads .file-name').first.inner_text()==primary.name
            lang('zh-CN');assert loc('#uploads .file-name').first.inner_text()==primary.name
            assert '打开图层' in loc('#uploads').inner_text();page.get_by_text('打开图层',exact=True).click();wait_ok()
            # Keyboard activation remains native and accessible despite hidden native chrome.
            second=loc('#uploads input[type=file]').nth(1);second.focus()
            chooser(lambda:second.press('Space'),comparison)
            assert loc('#uploads .file-name').nth(1).inner_text()==comparison.name
            page.get_by_text('打开图层',exact=True).click();wait_ok();loc('#checkSpatial').click();wait_ok()
            snap=page.evaluate('view.project.snapshot');result=snap['result'];sp=result['summary']['spatial_summary']
            if args.real_data:
                expected=independent_counts(primary,comparison,result['metadata']['analysis_crs'])
                assert all(expected[k]==sp['pairs'][k] for k in ('raw_intersecting','positive_area','threshold_candidates'))
                for role in ('primary','comparison'):
                    for key in ('in_scope','no_candidate'):assert expected[role+'_'+key]==sp['layers'][role][key]
            else:expected=None
            assert loc('#reviewOverview button').count()==4 and loc('#workflowGuide').is_visible()
            assert '下一步做什么' in loc('#guideHeadline').inner_text();assert '打开空间复核线索' in loc('#guideSpatial').inner_text()
            assert page.evaluate("document.querySelector('#side details > summary')!==null")
            summary=page.get_by_text('质量摘要',exact=False).first.locator('..');assert summary.evaluate('(el)=>!el.open')
            screenshot('03-compare-zh.png');loc('#guideSpatial').click();assert loc('#filterRelation').input_value()=='anomalies';assert page.evaluate('isSpatialReviewCue(view.project.snapshot.result.cases.find(c=>c.id===selected))')
            assert '复核当前案例' in loc('#guideSpatial').inner_text();loc('#guideSpatial').click();assert loc('#side select').evaluate('(el)=>document.activeElement===el')
            note='Review candidate only: verify source date, coverage and object definition; no missing-data claim.'
            loc('#side select').select_option('Needs investigation');loc('#side textarea').fill(note)
            case=page.evaluate('selected');rev=page.evaluate('JSON.stringify(view.project.reviews)')
            loc('#focusMap').click();screenshot('04-guided-review-zh.png');lang('en');assert loc('#side textarea').input_value()==note
            assert page.evaluate('JSON.stringify(view.project.reviews)')==rev and page.evaluate('view.project.snapshot.sha256')==snap['sha256'];lang('zh-CN')
            loc('#guideAttributes').click();assert loc('#preflightPanel').evaluate('(el)=>el.open');assert loc('#preflightPanel summary').first.evaluate('(el)=>document.activeElement===el')
            screenshot('05-attribute-zh.png');loc('#guideDeliver').click();wait_ok();assert loc('#delivery').is_visible();loc('#exportScope').select_option('filtered')
            project=download('save','project.json');md=download('markdown','review.md');gpkg=download('exportGpkg','review.gpkg');download('exportCsvFeatures','features.csv');download('exportCsvPairs','pairs.csv')
            assert note in md.read_text(encoding='utf8');saved=json.loads(project.read_text(encoding='utf8'));assert saved['snapshot']['sha256']==snap['sha256'] and saved['reviews'][case]['note']==note
            with sqlite3.connect(gpkg) as db:
                a={r[0] for r in db.execute('SELECT feature_uid FROM primary_review')};b={r[0] for r in db.execute('SELECT feature_uid FROM comparison_review')}
                for x,y in db.execute('SELECT primary_feature_uid,comparison_feature_uid FROM candidate_pairs'):assert x in a and y in b
            screenshot('06-delivery-zh.png');page.reload();loc('body:not([inert])').wait_for();assert loc('#language').input_value()=='zh-CN'
            # Header custom file control also opens real project picker.
            chooser(lambda:loc('.project-picker .file-button').click(),project,allow_historical=True)
            assert '数据源不可用' in loc('#side').inner_text() and loc('.project-picker .file-name').inner_text()=='未选择文件'
            loc('#import').click()
            for i,path in enumerate((primary,comparison)):
                chooser(lambda i=i:loc('#uploads .file-button').nth(i).click(),path);page.get_by_text('打开图层',exact=True).click();wait_ok()
            loc('#rebind').click();wait_ok();assert page.evaluate('view.project.snapshot.sha256')==snap['sha256']
            loc('#reviewOverview button').nth(3).click();assert loc('#side textarea').input_value()==note
            loc('#aoiMode').select_option('explicit');assert loc('#aoiFile').get_attribute('aria-label')=='选择 AOI 文件';assert loc('#aoiControls .file-name').inner_text()=='未选择文件'
            loc('#side textarea').fill(note+' updated')
            replacement=Path(folder)/'replacement.geojson';replacement.write_bytes(primary.read_bytes());loc('#import').click()
            with page.expect_file_chooser() as pending:loc('#uploads .file-button').first.click()
            pending.value.set_files(replacement);loc('#unsavedDialog').wait_for();loc('#unsavedCancel').click();loc('#unsavedDialog').wait_for(state='hidden')
            assert loc('#uploads .file-name').first.inner_text()=='未选择文件';loc('#compare').click();assert loc('#side textarea').input_value()==note+' updated'
            page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert server.session.attempted==0 and not errors,errors
            report={'data_kind':'public-source' if args.real_data else 'synthetic','snapshot':snap['sha256'],'cases':sp['cases'],'independent':expected,'native_choose_cta_keyboard_labels':True,'guide_spatial_attributes_delivery':True,'review_export_reopen_rebind':True,'filtered_export_closed':True,'cancel_filename_and_note_preserved':True,'narrow_no_overflow':True,'external_api_calls':0}
            (args.out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf8');print('OWNER UX PASS',json.dumps(report))
        finally:browser.close();server.shutdown()

if __name__=='__main__':main()
