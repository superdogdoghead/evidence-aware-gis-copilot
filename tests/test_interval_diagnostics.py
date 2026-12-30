import copy,csv,io,json,unittest,math
from generic_interval_diagnostics import comparison,reopen
from generic_observation_validation import _observations
RAW='id,a_lo,a_hi,a_point,b_lo,b_hi,b_point\n001,-2,2,0,-4,4,0\n002,0,2,1,1,3,2\n003,1,0,,0,2,1\n004,,2,1,0,2,1\n005,3,3,10,3,4,3.5\n006,-2,-1,-1.5,-3,0,-1\n'
REF='id,observed\n001,-3\n002,2\n003,1\n004,2\n005,\n999,5\n'
def args(kind='central_prediction',ref=True):
 c={'id_column':'id','methods':[{'label':'A','lower':'a_lo','upper':'a_hi','point':'a_point'},{'label':'B','lower':'b_lo','upper':'b_hi','point':'b_point'}], 'kind':kind,'nominal':90 if kind in ('central_prediction','other_prediction','confidence','credible') else None,'quantiles':[5,95] if kind=='descriptive_quantiles' else None,'quantity':'signed anomaly','unit':'K','period':'synthetic period','support':'synthetic stable cells','point_statistic':'mean','source':'synthetic conditional predictions','confirmed':True,'reference':None}
 if ref:c['reference']={**{k:c[k] for k in ('quantity','unit','period','support')},'id_column':'id','value_column':'observed','source':'synthetic independent draw only','relationship':'independent','confirmed':True}
 return {'raw':RAW,'config':c,'reference_raw':REF if ref else None}
class IntervalTests(unittest.TestCase):
 def test_common_sample_directions_width_and_equal_tail_score(self):
  r=comparison(**args())['result'];s=r['sample'];a,b=r['methods']
  self.assertEqual((s['roster_n'],s['common_n'],s['reference_scored_n']),(6,4,2));self.assertEqual(s['reference_outside_roster_ids'],['999']);self.assertEqual(s['reference_status_counts'],{'numeric':4,'missing_value':1,'absent_id':1})
  self.assertEqual(s['status_counts'],{'incomplete_intervals':2,'reference_value_missing':1,'reference_id_absent':1,'scored':2})
  self.assertEqual(a['interval_status_counts'],{'valid':4,'reversed':1,'missing_lower':1});self.assertEqual(a['point_status_counts']['outside'],1)
  self.assertEqual(a['mean_width_common'],1.75);self.assertEqual(b['mean_width_common'],3.5)
  ae=a['reference_metrics'];be=b['reference_metrics'];self.assertEqual((ae['covered_n'],ae['below_n'],ae['above_n']),(1,1,0));self.assertEqual(ae['empirical_coverage_pct'],50);self.assertEqual(ae['coverage_gap_pp'],-40);self.assertAlmostEqual(ae['mean_interval_score'],13)
  self.assertEqual(be['empirical_coverage_pct'],100);self.assertAlmostEqual(be['mean_interval_score'],5);self.assertEqual(ae['mean_width_scored'],3)
  self.assertEqual(r['rows'][4]['methods'][0]['width'],0);self.assertEqual(r['rows'][4]['methods'][0]['status'],'valid');self.assertEqual(r['rows'][4]['methods'][0]['point_status'],'outside')
 def test_semantics_gate_and_other_predictive_interval(self):
  for kind in ('confidence','credible','descriptive_quantiles','sensitivity_range'):
   with self.assertRaisesRegex(ValueError,'cannot validate'):comparison(**args(kind))
   r=comparison(**args(kind,False))['result'];self.assertIsNone(r['sample']['reference_scored_n']);self.assertIsNone(r['score_source']);self.assertTrue(all(m['reference_metrics'] is None for m in r['methods']))
  r=comparison(**args('other_prediction'))['result'];self.assertEqual(r['methods'][0]['reference_metrics']['empirical_coverage_pct'],50);self.assertIsNone(r['methods'][0]['reference_metrics']['mean_interval_score']);self.assertIsNone(r['score_source'])
 def test_invalid_levels_comparability_and_reference_confirm(self):
  for level in (0,100,-10,True,'90',math.nan):
   p=args();p['config']['nominal']=level
   with self.assertRaisesRegex(ValueError,'Nominal level'):comparison(**p)
  p=args('descriptive_quantiles',False);p['config']['quantiles']=[95,5]
  with self.assertRaisesRegex(ValueError,'strictly ordered'):comparison(**p)
  for k in ('quantity','unit','period','support'):
   p=args();p['config']['reference'][k]='different'
   with self.assertRaisesRegex(ValueError,'exactly match'):comparison(**p)
  p=args();p['config']['reference']['confirmed']=False
  with self.assertRaisesRegex(ValueError,'Confirm reference'):comparison(**p)
 def test_exact_reopen_and_tamper(self):
  p=args();r=comparison(**p);self.assertEqual(reopen(**p,evidence=r['evidence_json']),r)
  for key in ('raw','reference_raw'):
   other=copy.deepcopy(p);other[key]=other[key].replace('001,','0001,',1)
   with self.assertRaisesRegex(ValueError,'differs'):reopen(**other,evidence=r['evidence_json'])
  other=copy.deepcopy(p);other['config']['nominal']=80
  with self.assertRaisesRegex(ValueError,'differs'):reopen(**other,evidence=r['evidence_json'])
  bad=json.loads(r['evidence_json']);bad['sample']['common_n']=999
  with self.assertRaisesRegex(ValueError,'seal mismatch'):reopen(**p,evidence=json.dumps(bad))
 def test_missing_and_no_common_no_reference(self):
  p=args();p['raw']='id,a_lo,a_hi,a_point,b_lo,b_hi,b_point\nA,,,1,0,1,1\nB,1,,2,3,1,3\n';r=comparison(**p)['result'];self.assertEqual(r['sample']['common_n'],0);self.assertEqual(r['sample']['reference_scored_n'],0);self.assertIsNone(r['methods'][0]['mean_width_common']);self.assertIsNone(r['methods'][0]['reference_metrics']['mean_interval_score']);self.assertEqual(r['methods'][0]['interval_status_counts'],{'missing_both':1,'missing_upper':1})
 def test_signed_parser_backwards_compatible_and_bad_values(self):
  with self.assertRaisesRegex(ValueError,'nonnegative'):_observations('id,x\nA,-1\n','id','x')
  self.assertEqual(_observations('id,x\nA,-1\n','id','x',nonnegative=False),{'A':-1.0})
  for val in ('NaN','Infinity','text'):
   p=args();p['raw']=p['raw'].replace('001,-2','001,'+val)
   with self.assertRaises(ValueError):comparison(**p)
  p=args();p['raw']+='001,0,2,1,0,2,1\n'
  with self.assertRaisesRegex(ValueError,'Duplicate'):comparison(**p)
 def test_shared_point_column_and_formula_safe_id(self):
  p=args();p['config']['methods'][1]['point']='a_point';p['raw']=p['raw'].replace('001,','=1+1,');p['reference_raw']=p['reference_raw'].replace('001,','=1+1,');r=comparison(**p);self.assertTrue(any(x['stable_id']=="'=1+1" for x in csv.DictReader(io.StringIO(r['csv']))))
 def test_point_optional_does_not_change_common_denominator(self):
  p=args();p['config']['methods'][0]['point']=None;p['config']['methods'][1]['point']=None;p['config']['point_statistic']=None; r=comparison(**p)['result'];self.assertEqual(r['sample']['common_n'],4);self.assertEqual(r['methods'][0]['point_status_counts'],{'not_selected':6})
 def test_four_method_mappings_same_roster(self):
  p=args('central_prediction',False)
  p['config']['methods'] += [{'label':'C','lower':'b_lo','upper':'a_hi','point':'a_point'},{'label':'D','lower':'a_lo','upper':'b_hi','point':'b_point'}]
  r=comparison(**p)['result'];self.assertEqual(len(r['methods']),4);self.assertEqual(r['sample']['roster_n'],6);self.assertTrue(all(m['common_n']==r['sample']['common_n'] for m in r['methods']))
