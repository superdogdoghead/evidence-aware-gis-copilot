"""Offline Chinese owner-review acceptance (synthetic geometry, no private data).

Run: python -B evaluation/zh_review_browser.py OUTPUT_DIR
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


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('out',type=Path);args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False,Workspace(folder))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        (primary,comparison),_=make_synthetic_suite(Path(folder));*_,aoi=make_synthetic_preflight_suite(Path(folder))
        # Field/category strings deliberately coincide with UI labels: never translate them.
        for path in (primary,comparison):
            doc=json.loads(path.read_text(encoding='utf8'))
            for f in doc['features']:f['properties']['Primary']='Comparison'
            path.write_text(json.dumps(doc),encoding='utf8')
        executable=os.getenv('GIS_BROWSER_EXECUTABLE')
        browser=pw.chromium.launch(**({'executable_path':executable} if executable else {'channel':'chrome'}),headless=True,args=['--disable-background-networking','--no-proxy-server'])
        ctx=browser.new_context(viewport={'width':1440,'height':940},accept_downloads=True)
        ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(server.origin+'/') else route.abort())
        page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));loc=page.locator
        def wait_ok():
            loc('body:not([inert])').wait_for();assert not loc('#message.warn').count(),loc('#message').inner_text()
        def lang(value):
            loc('#language').select_option(value);assert loc('html').get_attribute('lang')==value
        def load():
            for i,path in enumerate((primary,comparison)):
                loc('#uploads input[type=file]').nth(i).set_input_files(path);wait_ok()
                page.get_by_text('打开图层',exact=True).click();wait_ok()
        def download(button,name):
            with page.expect_download() as save:
                loc('#'+button).click();wait_ok()
            dest=args.out/name;save.value.save_as(dest);return dest
        try:
            page.goto(server.origin+'/generic');page.get_by_text('Choose two local polygon sources',exact=False).wait_for()
            assert loc('#language').input_value()=='en';lang('zh-CN')
            assert '导入' in loc('#import').inner_text() and '空间对应' in loc('#checkSpatial').inner_text()
            loc('#checkSpatial').click();loc('#message.warn').wait_for();assert '请先打开两个图层' in loc('#message').inner_text()
            page.screenshot(path=args.out/'zh-import.png')
            load();loc('#checkSpatial').click();wait_ok()
            snap=page.evaluate('view.project.snapshot.sha256');config=page.evaluate('JSON.stringify(view.project.snapshot.result.metadata.configuration)')
            assert '个案例' in loc('#count').inner_text();assert '待复核线索' in loc('#reviewOverview').inner_text()
            assert '属性比较准备度' in loc('#preflightPanel summary').first.inner_text()
            before=loc('#focusMap').get_attribute('aria-pressed')
            loc('#focusMap').click();page.wait_for_timeout(100)
            after=loc('#focusMap').get_attribute('aria-pressed');assert before!=after
            assert loc('#focusMap').inner_text()==('编辑设置' if after=='true' else '收起设置')
            loc('#reviewOverview button').nth(2).click();assert loc('#filterRelation').input_value()=='no_candidate'
            loc('#locate').click();assert '无候选' in loc('#side').inner_text()
            note='Primary / Comparison：原始字段与备注保持不变。';loc('#side select').select_option('Needs investigation');loc('#side textarea').fill(note)
            case=page.evaluate('selected');rev=page.evaluate('JSON.stringify(view.project.reviews)');assert loc('#side select option:checked').inner_text()=='待进一步调查'
            page.screenshot(path=args.out/'zh-review.png')
            lang('en');assert 'No candidate' in loc('#filterRelation option:checked').inner_text();assert loc('#side textarea').input_value()==note
            lang('zh-CN');assert loc('#side textarea').input_value()==note;assert page.evaluate('selected')==case
            assert page.evaluate('JSON.stringify(view.project.reviews)')==rev and page.evaluate('view.project.snapshot.sha256')==snap
            assert page.evaluate('JSON.stringify(view.project.snapshot.result.metadata.configuration)')==config
            replacement=Path(folder)/'replacement.geojson';replacement.write_bytes(primary.read_bytes())
            loc('#import').click();loc('#uploads input[type=file]').first.set_input_files(replacement)
            loc('#unsavedDialog').wait_for();assert '未保存' in loc('#unsavedTitle').inner_text() and '1 条未保存' in loc('#unsavedMessage').inner_text()
            page.screenshot(path=args.out/'zh-unsaved-dialog.png');loc('#unsavedCancel').click();loc('#unsavedDialog').wait_for(state='hidden')
            loc('#compare').click();assert loc('#side textarea').input_value()==note
            loc('#deliver').click();wait_ok();assert '本地交付' in loc('#delivery').inner_text()
            loc('#exportScope').select_option('filtered');assert '当前筛选案例' in loc('#exportCount').inner_text()
            zh_project=download('save','zh-project.json');zh_md=download('markdown','zh.md');zh_gpkg=download('exportGpkg','zh.gpkg');zh_features=download('exportCsvFeatures','zh_features.csv');zh_pairs=download('exportCsvPairs','zh_pairs.csv')
            page.screenshot(path=args.out/'zh-delivery.png')
            lang('en');en_project=download('save','en-project.json');en_md=download('markdown','en.md');en_gpkg=download('exportGpkg','en.gpkg');en_features=download('exportCsvFeatures','en_features.csv');en_pairs=download('exportCsvPairs','en_pairs.csv')
            # Exact semantic/project equality and identical deterministic Markdown; GPKG schema unchanged.
            assert json.loads(zh_project.read_bytes())==json.loads(en_project.read_bytes())
            assert zh_md.read_bytes()==en_md.read_bytes();assert zh_features.read_bytes()==en_features.read_bytes() and zh_pairs.read_bytes()==en_pairs.read_bytes()
            with sqlite3.connect(zh_gpkg) as zh_db, sqlite3.connect(en_gpkg) as en_db:
                for table in ('primary_review','comparison_review','candidate_pairs','export_summary'):
                    assert zh_db.execute(f'SELECT * FROM {table}').fetchall()==en_db.execute(f'SELECT * FROM {table}').fetchall(),table
            lang('zh-CN');page.reload();loc('body:not([inert])').wait_for();assert loc('#language').input_value()=='zh-CN'
            loc('#project').set_input_files(zh_project);loc('body:not([inert])').wait_for();assert '数据源不可用' in loc('#side').inner_text();assert not loc('#side textarea').count()
            loc('#import').click();load();loc('#rebind').click();wait_ok();assert page.evaluate('view.project.snapshot.sha256')==snap
            loc('#reviewOverview button').nth(3).click();assert loc('#side textarea').input_value()==note
            loc('#explore').click();assert '字段清单' in loc('#side').inner_text();assert 'Primary' in loc('#side').inner_text()
            loc('#compare').click()
            if loc('#focusMap').get_attribute('aria-pressed')=='true':loc('#focusMap').click()
            loc('#aoiMode').select_option('explicit');bad_aoi=Path(folder)/'bad_aoi.geojson';bad_aoi.write_text('invalid JSON',encoding='utf8')
            loc('#aoiFile').set_input_files(bad_aoi);loc('body:not([inert])').wait_for();assert 'AOI 文件不是有效 JSON' in loc('#message').inner_text()
            loc('#aoiFile').set_input_files(aoi);loc('body:not([inert])').wait_for();assert 'AOI 已验证' in loc('#message').inner_text()
            loc('#run').click();wait_ok();assert page.evaluate('view.project.snapshot.sha256')!=snap
            assert page.evaluate('view.project.snapshot.result.metadata.aoi.sha256')==page.evaluate('activeAoi.sha256')
            assert aoi.name in loc('#aoiStatus').inner_text()
            loc('#guideAttributes').click()
            loc('#preflightPanel summary').nth(1).click();loc('#preflightPanel button').first.click()
            if loc('#focusMap').get_attribute('aria-pressed')=='true':loc('#focusMap').click()
            before_mapping=page.evaluate('view.project.snapshot.sha256')
            loc('#run').click()
            if loc('#unsavedDialog').is_visible():loc('#unsavedContinue').click()
            page.wait_for_function('(old)=>!stale && view.project.snapshot.sha256!==old',arg=before_mapping,timeout=10000)
            wait_ok()
            loc('#guideAttributes').click()
            assert '待确认' in loc('#rows').inner_text();assert '0 项可比' in loc('#preflightPanel').inner_text(),ascii(loc('#preflightPanel').inner_text())
            # Source field and mapping enum values are unchanged even when their labels localize.
            field_opts=loc('#rows select').first.locator('option');assert any(x.inner_text()=='Primary' and x.get_attribute('value')=='Primary' for x in field_opts.all())
            page.screenshot(path=args.out/'zh-preflight.png');page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert server.session.attempted==0 and not errors,errors
            (args.out/'report.json').write_text(json.dumps({'snapshot':snap,'case':case,'switch_preserved_config_review_snapshot':True,'project_equal':True,'markdown_byte_equal':True,'csv_byte_equal':True,'gpkg_user_tables_equal':True,'invalid_aoi_zh':True,'narrow_no_overflow':True,'reload_language_persistent':True,'rebind_note_preserved':True,'field_names_raw':True,'external_api_calls':0},indent=2),encoding='utf8')
            print('ZH OWNER REVIEW PASS',snap)
        finally:browser.close();server.shutdown()

if __name__=='__main__':main()
