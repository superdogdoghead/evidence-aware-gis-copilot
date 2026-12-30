"use strict";
// Presentation-only index of already-computed, source-bound facts. No matching,
// tolerance execution, identity inference, mutations, or persisted classifications.
(function(root){
 const groups=[
  ["triage_all","All flagged","全部线索"],
  ["triage_primary","Primary unpaired","主源无候选"],
  ["triage_comparison","Comparison unpaired","对比源无候选"],
  ["triage_complex","Complex relation","复杂关系"],
  ["triage_geometry","Geometry warning","几何提示"],
  ["triage_difference","Attribute attention","属性差异"],
  ["triage_attribute_check","Attribute check","属性待确认"]
 ];
 const cache=new WeakMap();
 const attributeReasons=new Set(["missing","invalid","incompatible_semantics","compatibility_unverified","incompatible_units","unsupported_method"]);
 function build(result){
  if(cache.has(result))return cache.get(result);
  const byCase=new Map(result.cases.map(c=>[c.id,{groups:new Set(),attribute:[],geometry:[...c.warnings],rejectedPositive:0,boundaryOnly:0}]));
  const members={alkis:new Map(),osm:new Map()};
  for(const c of result.cases){
   const rec=byCase.get(c.id);
   for(const role of ["alkis","osm"])for(const uid of c.members[role])members[role].set(uid,c.id);
   if(c.relation==="no_candidate"){
    if(c.members.alkis.length)rec.groups.add("triage_primary");
    if(c.members.osm.length)rec.groups.add("triage_comparison");
   }else if(c.relation!=="one_to_one")rec.groups.add("triage_complex");
   if(c.warnings.some(w=>["weak_overlap","competing_below_threshold","crosses_aoi_boundary"].includes(w)))rec.groups.add("triage_geometry");
  }
  for(const e of result.intersections||[]){
   const touched=new Set([members.alkis.get(e.alkis),members.osm.get(e.osm)]);
   for(const id of touched){
    const c=byCase.get(id);if(!c)continue;
    if(!e.accepted&&e.intersection_m2>0)c.rejectedPositive++;
    if(e.intersection_m2===0)c.boundaryOnly++;
   }
  }
  const map=new Map((result.metadata.configuration.mapping.mappings||[]).map(r=>[r.id,r]));
  const oneToOne=new Set(result.cases.filter(c=>c.relation==="one_to_one").map(c=>c.id));
  let comparableCount=0,confirmedCount=0;
  for(const row of map.values())if(row.confirmation==="confirmed")confirmedCount++;
  for(const f of result.facts||[]){
   if(!oneToOne.has(f.case_id))continue;
   const rec=byCase.get(f.case_id),row=map.get(f.mapping_id);if(!rec||row?.confirmation!=="confirmed")continue;
   const reasons=[];
   if(f.state==="comparable"){
    comparableCount++;
    if(f.literal_equal===false)reasons.push(["triage_difference","literal_difference"]);
    if(f.metrics){
     if(f.metrics.within_absolute===false||f.metrics.within_relative===false)reasons.push(["triage_difference","outside_tolerance"]);
     else if(f.disagreement===true&&row.tolerance==null&&row.relative_tolerance_percent==null)reasons.push(["triage_difference","difference_no_tolerance"]);
     if(row.relative_tolerance_percent!=null&&!("within_relative" in f.metrics))reasons.push(["triage_attribute_check","relative_unavailable"]);
    }
   }else if((f.reasons||[]).some(r=>attributeReasons.has(r))){
    reasons.push(["triage_attribute_check",f.literal_equal===false?"literal_unverified":"not_comparable"]);
   }
   for(const [group,reason] of reasons){
    rec.groups.add(group);rec.attribute.push({group,reason,mapping_id:f.mapping_id,evidence_id:f.evidence_id});
   }
  }
  for(const rec of byCase.values())if(rec.groups.size)rec.groups.add("triage_all");
  const index={byCase,confirmedCount,comparableCount,mappingCount:map.size};cache.set(result,index);return index;
 }
 function matches(index,caseId,group){return index.byCase.get(caseId)?.groups.has(group)||false}
 function rank(index,c){
  const flags=index.byCase.get(c.id)?.groups||new Set();
  return flags.has("triage_complex")?0:flags.has("triage_primary")||flags.has("triage_comparison")?1:
   flags.has("triage_geometry")?2:flags.has("triage_difference")?3:flags.has("triage_attribute_check")?4:5;
 }
 function pending(reviews,c){const state=reviews[c.id]?.state;return !state||state==="Needs investigation"}
 function summary(index,cases,reviews){
  const out={total:cases.length,pending:0,recorded:0,investigation:0,counts:Object.fromEntries(groups.map(([id])=>[id,{total:0,pending:0}]))};
  for(const c of cases){const open=pending(reviews,c);out.pending+=Number(open);out.recorded+=Number(Boolean(reviews[c.id]));out.investigation+=Number(reviews[c.id]?.state==="Needs investigation");
   for(const g of index.byCase.get(c.id)?.groups||[]){out.counts[g].total++;out.counts[g].pending+=Number(open)}
  }return out;
 }
 const api={groups,build,matches,rank,pending,summary};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.ReviewTriage=api;
})(typeof window!=="undefined"?window:globalThis);
