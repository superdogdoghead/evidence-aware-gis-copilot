"""Actual browser tests: public deterministic sensitivity and separate synthetic forecasts."""
import argparse,csv,hashlib,json,math,random
from statistics import NormalDist
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from guided_point_browser import serve

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,header,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
def main():
    a=argparse.ArgumentParser()
    for arg in ('out','public_pair','chrome'):a.add_argument(arg,type=Path)
    p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=True)
    public=json.loads(p.public_pair.read_text(encoding='utf-8'));assert len(public['rows'])==141
    pubfile=out/'public-sensitivity.csv';pubrows=[]
    for r in public['rows']:
        u=r['models']['uniform']['estimate'];w=r['models']['auxiliary']['estimate'];pubrows.append([r['stable_id'],.85*u,1.15*u,u,.85*w,1.15*w,w])
    header=['id','a_lo','a_hi','a_point','b_lo','b_hi','b_point'];save(pubfile,header,pubrows)
    # Separate synthetic DGP; interval definitions are frozen before observations are drawn.
    rng=random.Random(20261230);z=NormalDist().inv_cdf(.95);mrows=[];orows=[]
    for i in range(100):
        ident=f'S{i:03}';mu=i%11-5;sigma=1+(i%4)*.3
        a_lo,a_hi=mu-z*sigma,mu+z*sigma;b_lo,b_hi=mu-z*.55*sigma,mu+z*.55*sigma
        if i==98:b_hi=None
        if i==99:a_lo,a_hi=a_hi,a_lo
        mrows.append([ident,a_lo,a_hi,mu,b_lo,b_hi,mu+10 if i==0 else mu])
        y=rng.gauss(mu,sigma)
        if i==96:orows.append([ident,None])
        elif i!=97:orows.append([ident,y])
    orows.append(['outside',0]);model=out/'synthetic-intervals.csv';ref=out/'synthetic-reference.csv';save(model,header,mrows);save(ref,['id','observed'],orows)
    observed=dict(orows);expected=[]
    for idx in (1,4):
        pairs=[(row[idx],row[idx+1],observed[row[0]]) for row in mrows if row[2]>=row[1] and row[5] is not None and row[5]>=row[4] and observed.get(row[0]) is not None]
        below=sum(y<lo for lo,hi,y in pairs);above=sum(y>hi for lo,hi,y in pairs);n=len(pairs)
        expected.append({'n':n,'below':below,'above':above,'coverage':100*(n-below-above)/n,'width':sum(hi-lo for lo,hi,y in pairs)/n,'score':sum(hi-lo+20*max(lo-y,0)+20*max(y-hi,0) for lo,hi,y in pairs)/n})
    errors=[];external=[]
    with serve(Path(__file__).resolve().parents[1],out) as url,sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=str(p.chrome),headless=True,args=['--no-sandbox','--no-proxy-server','--disable-background-networking'])
        def context():
            c=b.new_context(viewport={'width':1600,'height':1000},accept_downloads=True);c.route('**/*',lambda r:r.continue_() if r.request.url.startswith(url+'/') else (external.append(r.request.url),r.abort()));pg=c.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto(url+'/home');pg.locator('[data-task="guided-interval"]').click();pg.locator('#lang').select_option('en');return c,pg
        def files(pg,input_file,reference=None):
            l=pg.locator;l('#intervalFile').set_input_files(input_file);expect(l('#fileStatus')).to_contain_text('Loaded')
            if reference:l('#refPanel summary').click();l('#refFile').set_input_files(reference);expect(l('#refStatus')).to_contain_text('Loaded')
        def setup(pg,kind,labels,source,quantity,unit,period,support,reference=False):
            l=pg.locator
            for i,prefix in enumerate(('a','b')):
                l(f'#method{i}_label').fill(labels[i]);l(f'#method{i}_lower').select_option(prefix+'_lo');l(f'#method{i}_upper').select_option(prefix+'_hi');l(f'#method{i}_point').select_option(prefix+'_point')
            l('#kind').select_option(kind)
            if kind in ('central_prediction','other_prediction','confidence','credible'):l('#nominal').fill('90')
            for k,v in {'quantity':quantity,'unit':unit,'period':period,'support':support,'source':source,'pointStatistic':'mean estimate'}.items():l('#'+k).fill(v)
            if reference:l('#copyRef').click();l('#refSource').fill('Synthetic independent Gaussian draws, illustrative DGP only');l('#relationship').select_option('independent');l('#refConfirm').check()
            l('#confirm').check()
        def download(pg,id,path):
            with pg.expect_download() as h:pg.locator(id).click()
            h.value.save_as(path);return path.read_bytes()
        c,pg=context();l=pg.locator;files(pg,pubfile);setup(pg,'sensitivity_range',['Uniform sensitivity','Raster sensitivity'],'Public P0 estimates scaled by fixed 0.85 and 1.15 factors for illustration; not probabilistic bounds or B2','Vor1919 count','buildings','2022-05-15','Published 100m stable cells')
        l('#run').click();expect(l('#results')).to_be_visible(timeout=60000);pub=json.loads(download(pg,'#evidence',out/'public-evidence.json'))
        assert pub['inputs']['interval_csv_sha256']==sha(pubfile) and pub['sample']['common_n']==141 and pub['sample']['reference_scored_n'] is None
        for i,col in enumerate((1,4)):assert math.isclose(pub['methods'][i]['mean_width_common'],sum(row[col+1]-row[col] for row in pubrows)/141,abs_tol=1e-10)
        assert all(m['reference_metrics'] is None for m in pub['methods']) and pub['score_source'] is None
        pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=out/'public-width-desktop.png');c.close()
        c,pg=context();l=pg.locator;files(pg,model,ref);setup(pg,'central_prediction',['Nominal Normal','Narrow model'],'SYNTHETIC forecasts: independent Gaussian noise, fixed seed 20261230; model B assumes 55% true spread','Synthetic signed anomaly','K','Synthetic experiment','Fictional stable cells',True)
        l('#run').click();expect(l('#results')).to_be_visible(timeout=60000);ev=download(pg,'#evidence',out/'interval-evidence.json');r=json.loads(ev)
        assert r['inputs']=={'interval_csv_sha256':sha(model),'reference_csv_sha256':sha(ref)}
        assert (r['sample']['roster_n'],r['sample']['common_n'],r['sample']['reference_scored_n'])==(100,98,96)
        assert r['sample']['reference_outside_roster_ids']==['outside'];assert r['methods'][0]['interval_status_counts']['reversed']==1 and r['methods'][1]['interval_status_counts']['missing_upper']==1 and r['methods'][1]['point_status_counts']['outside']==1
        for m,e in zip(r['methods'],expected):
            metrics=m['reference_metrics'];assert metrics['scored_n']==e['n'] and metrics['below_n']==e['below'] and metrics['above_n']==e['above']
            for k,v in [('empirical_coverage_pct',e['coverage']),('mean_width_scored',e['width']),('mean_interval_score',e['score'])]:assert math.isclose(metrics[k],v,abs_tol=1e-10),(k,metrics[k],v)
        rows=list(csv.DictReader(download(pg,'#csv',out/'interval-rows.csv').decode().splitlines()));assert len(rows)==100 and all(row['evidence_sha256']==r['sha256'] for row in rows)
        l('#chartMetric').select_option('coverage');pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=out/'interval-coverage-desktop.png');assert '90%' in l('#chartTitle').inner_text()
        l('#chartMetric').select_option('score');pg.screenshot(path=out/'interval-score-desktop.png');l('#chartMetric').select_option('coverage');pg.set_viewport_size({'width':390,'height':844});l('#lang').select_option('zh-CN');l('#results').scroll_into_view_if_needed();assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth+1');pg.screenshot(path=out/'interval-mobile.png');l('#lang').select_option('en')
        # Different quantity disallows scoring; reference cannot be silently ignored.
        l('#editSetup').click();l('#refUnit').fill('meters');assert l('#results').is_hidden() and l('#run').is_disabled();l('#confirm').check();l('#refConfirm').check();l('#run').click();expect(l('#status')).to_contain_text('exactly match');assert l('#results').is_hidden()
        l('#refUnit').fill('K');l('#kind').select_option('confidence');l('#confirm').check();l('#refConfirm').check();assert l('#refBlocked').is_visible() and l('#run').is_disabled()
        l('#kind').select_option('other_prediction');l('#confirm').check();l('#refConfirm').check();l('#run').click();expect(l('#results')).to_be_visible();other=json.loads(download(pg,'#evidence',out/'other-prediction.json'));assert other['score_source'] is None and other['methods'][0]['reference_metrics']['mean_interval_score'] is None and other['methods'][0]['reference_metrics']['empirical_coverage_pct'] is not None
        l('#editSetup').click();l('#kind').select_option('confidence');l('#clearRef').click();l('#confirm').check();l('#run').click();expect(l('#results')).to_be_visible();ci=json.loads(download(pg,'#evidence',out/'confidence-width.json'));assert ci['score_source'] is None and all(m['reference_metrics'] is None for m in ci['methods']);c.close()
        # Reopen actual exported evidence with original bytes, verify and reject modified input and seal.
        c,pg=context();l=pg.locator;files(pg,model,ref);l('#savedFile').locator('..').locator('summary').click();l('#savedFile').set_input_files(out/'interval-evidence.json');expect(l('#restore')).to_be_enabled();l('#restore').click();assert not l('#confirm').is_checked() and not l('#refConfirm').is_checked();l('#confirm').check();l('#refConfirm').check();l('#verify').click();expect(l('#status')).to_contain_text('recomputed and matched');assert download(pg,'#evidence',out/'reopened.json')==ev
        l('#editSetup').click();bad=json.loads(ev);bad['sample']['common_n']=0;(out/'tampered.json').write_text(json.dumps(bad));l('#savedFile').set_input_files(out/'tampered.json');expect(l('#savedStatus')).to_contain_text('tampered.json');l('#verify').click();expect(l('#status')).to_contain_text('seal mismatch');assert l('#results').is_hidden()
        changed=out/'changed.csv';changed.write_bytes(model.read_bytes()+b'extra,0,1,0,0,1,0\r\n');l('#intervalFile').set_input_files(changed);expect(l('#fileStatus')).to_contain_text('changed.csv');l('#savedFile').set_input_files(out/'interval-evidence.json');expect(l('#savedStatus')).to_contain_text('interval-evidence.json');l('#restore').click();l('#confirm').check();l('#refConfirm').check();l('#verify').click();expect(l('#status')).to_contain_text('differs');assert l('#results').is_hidden();c.close();b.close()
    assert not errors and not external,(errors,external)
    print(json.dumps({'public_descriptive':{'n':pub['sample']['common_n'],'width':[m['mean_width_common'] for m in pub['methods']]},'synthetic':r['sample'],'independent_calculation':expected,'page_errors':errors,'external_requests':external},indent=2))
if __name__=='__main__':main()
