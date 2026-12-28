"""Owner-review UI workflow: real/offline local polygon sources, independent Shapely reference.

Usage: python -B evaluation/review_workflow_browser.py OUT PRIMARY.geojson COMPARISON.geojson
Optional GIS_BROWSER_EXECUTABLE selects an installed Chromium binary instead of Chrome.
Original data/outputs stay local. No API planning or external network use in browser.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from inspector_bridge import Bridge, Session, Workspace
from evaluation.g52_browser import load_layers


def independent_counts(primary, comparison, crs):
    """Independent brute-force intersections of valid WGS84 GeoJSON; not engine helpers."""
    project = Transformer.from_crs('OGC:CRS84', crs, always_xy=True).transform
    def read(path):
        geometries = [shape(f['geometry']) for f in json.loads(path.read_text(encoding='utf8'))['features']]
        assert all(g.geom_type in ('Polygon', 'MultiPolygon') and g.is_valid for g in geometries)
        return [transform(g, project, interleaved=False) for g in geometries]
    left, right = read(primary), read(comparison)
    raw = positive = 0
    accepted = []
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            if not a.intersects(b):
                continue
            raw += 1
            area = a.intersection(b).area
            positive += area > 0
            iou, pa, pb = area / (a.area+b.area-area), area/a.area, area/b.area
            if area >= 4 and (iou >= .5 or max(pa,pb) >= .65 and min(pa,pb) >= .10):
                accepted.append((i,j))
    return dict(raw_intersecting=raw, positive_area=positive, threshold_candidates=len(accepted),
                primary_in_scope=len(left), comparison_in_scope=len(right),
                primary_no_candidate=len(left)-len({i for i,j in accepted}),
                comparison_no_candidate=len(right)-len({j for i,j in accepted}))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('out',type=Path); ap.add_argument('primary',type=Path); ap.add_argument('comparison',type=Path)
    args=ap.parse_args(); out=args.out; out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as folder, Bridge(0,Session(0,False, Workspace(folder))) as server,sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        executable=os.getenv('GIS_BROWSER_EXECUTABLE')
        launch={'executable_path':executable} if executable else {'channel':'chrome'}
        browser=pw.chromium.launch(**launch,headless=True,args=['--disable-background-networking','--no-proxy-server'])
        context=browser.new_context(viewport={'width':1440,'height':940},accept_downloads=True)
        context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(server.origin+'/') else route.abort())
        errors=[]; page=context.new_page(); page.on('pageerror',lambda e: errors.append(str(e))); loc=page.locator
        def wait_ok():
            loc('body:not([inert])').wait_for(); assert not loc('#message.warn').count(),loc('#message').inner_text()
        def download(button, name):
            with page.expect_download() as save:
                loc('#'+button).click(); wait_ok()
            dest=out/name; save.value.save_as(dest); return dest
        try:
            page.goto(server.origin+'/generic'); page.get_by_text('Choose two local polygon sources',exact=False).wait_for()
            load_layers(page,args.primary,args.comparison);loc('#checkSpatial').click(); wait_ok()
            snap=page.evaluate('view.project.snapshot'); result=snap['result']; summary=result['summary']['spatial_summary']
            reference=independent_counts(args.primary,args.comparison,result['metadata']['analysis_crs'])
            for k in ('raw_intersecting','positive_area','threshold_candidates'):
                assert reference[k]==summary['pairs'][k], (k,reference,summary)
            for role in ('primary','comparison'):
                for field in ('in_scope','no_candidate'):
                    assert reference[role+'_'+field]==summary['layers'][role][field]
            cards=loc('#reviewOverview button'); assert cards.count()==4
            assert cards.nth(0).locator('b').inner_text()==str(summary['cases']['total'])
            assert cards.nth(2).locator('b').inner_text()==str(summary['cases']['no_candidate_records'])
            assert cards.nth(3).locator('b').inner_text()=='0'
            before=loc('#stage').bounding_box()['width']; loc('#focusMap').click(); page.wait_for_timeout(150)
            assert loc('#stage').bounding_box()['width']>before and loc('#settings').is_visible()==False
            page.screenshot(path=out/'01-overview.png')
            assert summary['cases']['no_candidate_records']>0, 'Choose source pair with at least one no-candidate record for this flow.'
            cards.nth(2).click(); assert loc('#filterRelation').input_value()=='no_candidate'
            count=page.evaluate('reviewOverlay().length'); assert count==summary['cases']['no_candidate_records']
            assert page.evaluate('view.project.snapshot.result.cases.find(c=>c.id===selected).relation')=='no_candidate'
            loc('#locate').click(); page.wait_for_timeout(150)
            assert 'no single-pair IoU' in loc('.case-summary').inner_text()
            assert 'does not prove missing data' in loc('#side').inner_text()
            # The review form is reachable before opening any dense details.
            assert loc('#side textarea').bounding_box()['y']+loc('#side textarea').bounding_box()['height'] < 940
            loc('#reviewOverlay').uncheck(); assert page.evaluate('reviewOverlay().length')==0;loc('#reviewOverlay').check()
            note='Review candidate only: visually inspect source date, coverage and object definition; no missing-data claim.'
            loc('#side select').select_option('Needs investigation');loc('#side textarea').fill(note)
            case_id=page.evaluate('selected');assert cards.nth(3).locator('b').inner_text()=='1'
            page.screenshot(path=out/'02-review-case.png')
            loc('#deliver').click();wait_ok();loc('#exportScope').select_option('filtered');
            gpkg=download('exportGpkg','review-filtered.gpkg'); project=download('save','project.json'); md=download('markdown','review.md')
            assert note in md.read_text(encoding='utf8'); saved=json.loads(project.read_text(encoding='utf8'))
            assert saved['snapshot']['sha256']==snap['sha256'] and saved['reviews'][case_id]['note']==note
            with sqlite3.connect(gpkg) as db:
                db.row_factory=sqlite3.Row
                assert dict(db.execute('SELECT * FROM export_summary').fetchone())['cases']==summary['cases']['no_candidate_records']
                pids={r[0] for r in db.execute('SELECT feature_uid FROM primary_review')}; cids={r[0] for r in db.execute('SELECT feature_uid FROM comparison_review')}
                for a,b in db.execute('SELECT primary_feature_uid, comparison_feature_uid FROM candidate_pairs'):
                    assert a in pids and b in cids
            page.screenshot(path=out/'03-deliver.png')
            page.reload();loc('body:not([inert])').wait_for();loc('#project').set_input_files(project);loc('body:not([inert])').wait_for()
            assert 'sources unavailable' in loc('#side').inner_text() and not loc('#side textarea').count()
            assert cards.nth(0).is_disabled()
            loc('#import').click();load_layers(page,args.primary,args.comparison);loc('#rebind').click();wait_ok()
            assert page.evaluate('view.project.snapshot.sha256')==snap['sha256'];cards.nth(3).click();assert loc('#side textarea').input_value()==note
            assert not errors,errors;assert server.session.attempted==0
            report={'snapshot':snap['sha256'],'source_sha256s':{str(p.name):hashlib.sha256(p.read_bytes()).hexdigest() for p in (args.primary,args.comparison)},'independent':reference,'cases':summary['cases'],'review_case':case_id,'filtered_relation':'no_candidate','filtered_count':count,'review_rebind_verified':True,'gpkg_closed':True,'external_api_calls':0}
            (out/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(report))
        finally:
            browser.close();server.shutdown()

if __name__=='__main__':main()
