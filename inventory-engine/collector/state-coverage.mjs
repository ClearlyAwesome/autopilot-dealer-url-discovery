// Count verified geography, never infer states from dealer names.
const states="AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(" ");
export function stateCoverage(registry,records){
 const sourceById=new Map(registry.map(s=>[s.sourceId,s]));
 const out=Object.fromEntries(states.map(s=>[s,{candidateDealers:0,approvedDealers:0,freshAvailableVins:0,freshNewVins:0,freshUsedVins:0,unknownConditionVins:0}]));
 let unknownState=0;const candidates=new Set(),approved=new Set(),vinSets=new Map();
 for(const s of registry){
  if(!out[s.state]){unknownState++;continue;}
  const k=s.state+":"+s.dealerId;
  if(!candidates.has(k)){candidates.add(k);out[s.state].candidateDealers++;}
  if(s.status==="approved"&&s.automatedCollection===true&&s.consumerDisplay===true&&!approved.has(k)){approved.add(k);out[s.state].approvedDealers++;}
 }
 for(const r of records){
  const s=sourceById.get(r.sourceId);if(!s||!out[s.state]||r.freshness!=="fresh"||r.availability!=="available"||r.dealerId!==s.dealerId)continue;
  const k=s.state+":"+r.vin;
  if(!vinSets.has(k))vinSets.set(k,{state:s.state,conditions:new Set()});
  vinSets.get(k).conditions.add(r.condition||"unknown");
 }
 for(const v of vinSets.values()){const a=out[v.state];a.freshAvailableVins++;if(v.conditions.size===1&&v.conditions.has("new"))a.freshNewVins++;else if(v.conditions.size===1&&(v.conditions.has("used")||v.conditions.has("cpo")))a.freshUsedVins++;else a.unknownConditionVins++;}
 return {states:out,unknownState,statesWithFreshInventory:Object.values(out).filter(x=>x.freshAvailableVins>0).length,statesWithNewAndUsed:Object.values(out).filter(x=>x.freshNewVins&&x.freshUsedVins).length};
}
