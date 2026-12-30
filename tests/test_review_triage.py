"""Presentation-only risk index must not mislabel facts or mutate evidence."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
@unittest.skipUnless(shutil.which("node"),"Node is required for the pure browser helper test")
class TriageTests(unittest.TestCase):
    def test_overlap_progress_tolerances_and_guardrails(self):
        script=r'''
const assert=require("node:assert/strict");
const T=require("./inspector/review-triage.js");
const c=(id,relation,warnings=[],p=[id+"p"],q=[id+"q"])=>({id,relation,warnings,members:{alkis:p,osm:q}});
const cases=[c("a","no_candidate",["competing_below_threshold"],["A"],[]),c("b","no_candidate",[],[],["B"]),c("c","one_to_many"),c("d","one_to_one",["weak_overlap"]),c("e","one_to_one"),c("f","one_to_one"),c("g","one_to_one"),c("h","one_to_one")];
const rows=[{id:"num",confirmation:"confirmed",tolerance:{value:1},relative_tolerance_percent:null},{id:"no-limit",confirmation:"confirmed",tolerance:null,relative_tolerance_percent:null},{id:"exact",confirmation:"confirmed",tolerance:null,relative_tolerance_percent:null},{id:"pending",confirmation:"pending"}];
const facts=[
 {case_id:"d",mapping_id:"num",state:"comparable",disagreement:true,metrics:{within_absolute:false}},
 {case_id:"e",mapping_id:"num",state:"comparable",disagreement:true,metrics:{within_absolute:true}},
 {case_id:"f",mapping_id:"exact",state:"compatibility_unverified",literal_equal:false,reasons:["compatibility_unverified"]},
 {case_id:"g",mapping_id:"pending",state:"mapping_pending",reasons:["mapping_pending"]},
 {case_id:"h",mapping_id:"no-limit",state:"comparable",metrics:{},disagreement:true},
 {case_id:"a",mapping_id:"exact",state:"non_comparable_geometry",reasons:["non_comparable_geometry"]}
];
let result={cases,facts,metadata:{configuration:{mapping:{mappings:rows}}},intersections:[{alkis:"A",osm:"B",accepted:false,intersection_m2:2}]};
const before=JSON.stringify(result);const x=T.build(result);assert.equal(JSON.stringify(result),before);
assert(T.matches(x,"a","triage_primary"));assert(T.matches(x,"a","triage_geometry"));assert(T.matches(x,"b","triage_comparison"));assert(T.matches(x,"c","triage_complex"));
assert(T.matches(x,"d","triage_difference"));assert.equal(T.matches(x,"e","triage_difference"),false);
assert(T.matches(x,"f","triage_attribute_check"));assert.equal(T.matches(x,"f","triage_difference"),false);assert.equal(T.matches(x,"g","triage_all"),false);assert(T.matches(x,"h","triage_difference"));
assert.equal(x.byCase.get("a").rejectedPositive,1);assert.equal(x.byCase.get("b").rejectedPositive,1);
const reviews={a:{state:"Needs investigation"},d:{state:"Review completed"},b:{state:"Excluded from further review"}};
const s=T.summary(x,cases,reviews);assert.equal(s.total,8);assert.equal(s.pending,6);assert.equal(s.investigation,1);assert.equal(s.recorded,3);assert.equal(s.counts.triage_all.total,6);assert.equal(s.counts.triage_all.pending,4);
assert(T.rank(x,cases[2])<T.rank(x,cases[4]));
'''
        subprocess.run(["node","-e",script],cwd=ROOT,check=True)
