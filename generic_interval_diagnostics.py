"""Audit precomputed interval outputs; never fit a model or infer interval meaning."""
import csv
import io
import math
from collections import Counter
from generic_observation_validation import _observations, _label, _hash
from generic_point_review import _json, _sha, _csv_safe
from generic_grid_cross_scale import _parse

SCHEMA = 'research-interval-diagnostics/1'
PREDICTIVE = {'central_prediction', 'other_prediction'}
LEVEL_KINDS = PREDICTIVE | {'confidence', 'credible'}
KINDS = LEVEL_KINDS | {'descriptive_quantiles', 'sensitivity_range'}
CONFIG = {'id_column','methods','kind','nominal','quantiles','quantity','unit','period','support','point_statistic','source','confirmed','reference'}
METHOD = {'label','lower','upper','point'}
REF = {'id_column','value_column','quantity','unit','period','support','source','relationship','confirmed'}
MAX = 2000
SCORE_SOURCE = 'Gneiting & Raftery (2007), JASA 102:359–378, section 6.2 equation 43; https://doi.org/10.1198/016214506000001437'

def validate_config(c, ref_raw):
    if not isinstance(c,dict) or set(c)!=CONFIG or c['confirmed'] is not True: raise ValueError('Confirm interval meaning, common support, statistic and provenance')
    for key in ('id_column','quantity','unit','period','support','source'):_label(c[key],key,500 if key in ('support','source') else 120)
    if c['kind'] not in KINDS:raise ValueError('Declare one common interval meaning')
    if c['kind'] in LEVEL_KINDS:
        if type(c['nominal']) not in (int,float) or not math.isfinite(c['nominal']) or not 0.1<=c['nominal']<=99.9 or c['quantiles'] is not None:raise ValueError('Nominal level must be 0.1 to 99.9 percent; do not mix percentile notation')
    elif c['kind']=='descriptive_quantiles':
        q=c['quantiles']
        if c['nominal'] is not None or not isinstance(q,list) or len(q)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in q) or not 0<=q[0]<q[1]<=100:raise ValueError('Declare strictly ordered lower and upper descriptive percentile levels, not a nominal prediction level')
    elif c['nominal'] is not None or c['quantiles'] is not None:raise ValueError('Sensitivity ranges have no nominal probability level')
    methods=c['methods']
    if not isinstance(methods,list) or not 2<=len(methods)<=4:raise ValueError('Select 2–4 interval methods')
    labels=[];used=[];pairs=[];points=False
    for m in methods:
        if not isinstance(m,dict) or set(m)!=METHOD:raise ValueError('Each method needs an explicit label and lower/upper columns')
        for k in ('label','lower','upper'):_label(m[k],'method '+k,120)
        labels.append(m['label']);used.extend((m['lower'],m['upper']));pairs.append((m['lower'],m['upper'],m['point']))
        if m['lower']==m['upper']:raise ValueError('Select distinct lower and upper columns per method')
        if m['point'] is not None:_label(m['point'],'point column',120);used.append(m['point']);points=True
    if len(set(labels))!=len(labels) or len(set(pairs))!=len(pairs) or c['id_column'] in used:raise ValueError('Method labels and complete mappings must be distinct, and ID cannot be a bound or point')
    if points:_label(c['point_statistic'],'common point-estimate statistic',120)
    elif c['point_statistic'] is not None:raise ValueError('Point statistic must be omitted when no point columns are selected')
    ref=c['reference']
    if (ref is None)!=(ref_raw is None):raise ValueError('Reference CSV and declaration must be supplied together')
    if ref is not None:
        if c['kind'] not in PREDICTIVE:raise ValueError('Observed outcomes cannot validate parameter confidence/credible intervals, descriptive quantiles or sensitivity ranges; explicitly remove the reference')
        if not isinstance(ref,dict) or set(ref)!=REF or ref['confirmed'] is not True:raise ValueError('Confirm reference comparability and relationship')
        for k in ('id_column','value_column','quantity','unit','period','support','source'):_label(ref[k],'reference '+k,500 if k in ('support','source') else 120)
        if any(ref[k]!=c[k] for k in ('quantity','unit','period','support')):raise ValueError('Reference quantity, unit, period and spatial support must exactly match the interval outcome definition')
        if ref['relationship'] not in ('independent','same_source','unknown'):raise ValueError('Declare reference relationship')
    return methods,ref,sorted(set(used))

def average(items):
    return math.fsum(x/len(items) for x in items) if items else None

def interval_cell(lower,upper,point,has_point):
    if lower is None and upper is None:state='missing_both'
    elif lower is None:state='missing_lower'
    elif upper is None:state='missing_upper'
    elif upper<lower:state='reversed'
    else:state='valid'
    pstate='not_selected' if not has_point else 'missing' if point is None else 'unassessable' if state!='valid' else 'outside' if not lower<=point<=upper else 'inside'
    return {'lower':lower,'upper':upper,'point':point,'status':state,'point_status':pstate,'width':upper-lower if state=='valid' else None,'outcome':None,'interval_score':None}

def comparison(raw,config,reference_raw=None):
    methods,ref,columns=validate_config(config,reference_raw)
    data={col:_observations(raw,config['id_column'],col,nonnegative=False) for col in columns}
    ids=sorted(data[columns[0]])
    if len(ids)>MAX:raise ValueError('Interval diagnosis supports at most 2,000 roster IDs; subset explicitly')
    obs=_observations(reference_raw,ref['id_column'],ref['value_column'],nonnegative=False) if ref else {}
    if len(obs)>MAX:raise ValueError('Reference supports at most 2,000 IDs')
    rows=[];common=[];scored=[]
    for i in ids:
        cells=[interval_cell(data[m['lower']][i],data[m['upper']][i],data[m['point']][i] if m['point'] else None,m['point'] is not None) for m in methods]
        complete=all(c['status']=='valid' for c in cells); observed=obs.get(i)
        reference_status='not_supplied' if not ref else 'absent_id' if i not in obs else 'missing_value' if observed is None else 'numeric'
        if complete:common.append(i)
        if not complete:state='incomplete_intervals'
        elif not ref:state='interval_only'
        elif i not in obs:state='reference_id_absent'
        elif observed is None:state='reference_value_missing'
        else:
            state='scored';scored.append(i)
            for cell in cells:
                lower,upper=cell['lower'],cell['upper']
                direction='below' if observed<lower else 'above' if observed>upper else 'covered'
                cell['outcome']=direction
                # Equation 43 only for declared equal-tailed central predictive intervals.
                if config['kind']=='central_prediction':
                    alpha=1-config['nominal']/100
                    cell['interval_score']=cell['width']+2/alpha*(lower-observed if direction=='below' else observed-upper if direction=='above' else 0)
        rows.append({'stable_id':i,'status':state,'reference_status':reference_status,'observation':observed,'methods':cells})
    common_set=set(common);scored_set=set(scored);summaries=[]
    for j,m in enumerate(methods):
        cells=[r['methods'][j] for r in rows];complete=[r['methods'][j] for r in rows if r['stable_id'] in common_set];evaluated=[r['methods'][j] for r in rows if r['stable_id'] in scored_set]
        coverage=Counter(c['outcome'] for c in evaluated)
        n=len(evaluated);empirical=100*coverage['covered']/n if n else None
        summaries.append({'label':m['label'],'interval_status_counts':dict(Counter(c['status'] for c in cells)),
            'point_status_counts':dict(Counter(c['point_status'] for c in cells)),
            'valid_n':sum(c['status']=='valid' for c in cells),'common_n':len(complete),
            'mean_width_common':average([c['width'] for c in complete]),
            'reference_metrics':None if not ref else {
                'scored_n':n,'covered_n':coverage['covered'],'below_n':coverage['below'],'above_n':coverage['above'],
                'empirical_coverage_pct':empirical,'coverage_gap_pp':empirical-config['nominal'] if empirical is not None else None,
                'mean_width_scored':average([c['width'] for c in evaluated]),
                'mean_interval_score':average([c['interval_score'] for c in evaluated]) if config['kind']=='central_prediction' else None}})
    result={'schema':SCHEMA,'config':config,'inputs':{'interval_csv_sha256':_hash(raw),'reference_csv_sha256':_hash(reference_raw) if ref else None},
        'sample':{'roster_n':len(ids),'common_n':len(common),'common_ids_sha256':_sha(common),'reference_scored_n':len(scored) if ref else None,'reference_scored_ids_sha256':_sha(scored) if ref else None,'reference_rows':len(obs) if ref else None,'reference_outside_roster_ids':sorted(set(obs)-set(ids)),'reference_status_counts':dict(Counter(r['reference_status'] for r in rows)) if ref else None,'status_counts':dict(Counter(r['status'] for r in rows))},
        'methods':summaries,'rows':rows,'score_source':SCORE_SOURCE if config['kind']=='central_prediction' and ref else None,
        'limitations':['Precomputed intervals only; meaning, nominal level, support, point statistic and sources are user declarations, not authenticated.',
        'Widths use the common valid interval roster; reference metrics use one further common numeric subset. Missing and reversed bounds are not repaired or treated as zero.',
        'Point estimates outside intervals are flagged, not automatically invalid; a mean need not lie inside a central interval.',
        'Observed outcome checks are restricted to predictive intervals. Parameter, descriptive quantile and sensitivity intervals have no empirical outcome coverage; interval score requires declared equal-tailed central predictions.',
        'Empirical coverage is conditional on the comparison sample. Nominal level is a declared target, not achieved coverage; wider is not automatically better. No independence or representativeness is established.',
        'Do not sum marginal bounds as aggregate uncertainty. Dependence, spatial transferability and calibration outside the sample are not assessed.']}
    result['sha256']=_sha(result)
    return deliver(result)

def deliver(r):
    out=io.StringIO(newline='');w=csv.writer(out)
    fields=('lower','upper','point','status','point_status','width','outcome','interval_score')
    w.writerow(['stable_id','status','reference_status','observation']+[f'method_{j}_{k}' for j in range(1,len(r['methods'])+1) for k in fields]+['evidence_sha256'])
    for row in r['rows']:
        w.writerow([_csv_safe(row['stable_id']),row['status'],row['reference_status'],row['observation']]+[m[k] for m in row['methods'] for k in fields]+[r['sha256']])
    return {'result':r,'evidence_json':_json(r),'csv':out.getvalue()}

def reopen(raw,config,reference_raw,evidence):
    old=_parse(evidence,'Saved interval diagnosis')
    if old.get('schema')!=SCHEMA or old.get('sha256')!=_sha({k:v for k,v in old.items() if k!='sha256'}):raise ValueError('Saved interval evidence schema or seal mismatch')
    new=comparison(raw,config,reference_raw)
    if old['sha256']!=new['result']['sha256']:raise ValueError('Saved interval evidence differs from current source bytes or declarations')
    return new
