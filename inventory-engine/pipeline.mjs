function vinValid(vin) {
 if(typeof vin!=="string"||!/^[A-HJ-NPR-Z0-9]{17}$/.test(vin))return false;
 const letters={A:1,B:2,C:3,D:4,E:5,F:6,G:7,H:8,J:1,K:2,L:3,M:4,N:5,P:7,R:9,S:2,T:3,U:4,V:5,W:6,X:7,Y:8,Z:9};
 const weights=[8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2];
 const n=[...vin].reduce((s,c,i)=>s+(letters[c]??Number(c))*weights[i],0)%11;
 return vin[8]===(n===10?"X":String(n));
}

function approvedSource(registry, sourceId, url, now) {
 const s=registry.find(r=>r.sourceId===sourceId);
 if(!s||s.status!=="approved"||!s.dealerId||!s.evidenceRef||!s.approvedBy||!["licensed_feed","dealer_feed","permitted_page"].includes(s.kind)||s.consumerDisplay!==true||s.automatedCollection!==true||!Array.isArray(s.urls)||!s.urls.includes(url)||!Number.isFinite(Date.parse(s.expiresAt))||!Number.isFinite(Date.parse(now))||Date.parse(s.expiresAt)<=Date.parse(now))throw Error("Source is not approved for requested collection and display scope");
 if(!/^https:\/\/[a-z0-9.-]+(?:\/[^#\s]*)?$/i.test(url))throw Error("HTTPS source required");
 return s;
}

function importFeed(rows, mapping, registry, request) {
 const source=approvedSource(registry,request.sourceId,request.url,request.observedAt), accepted=new Map(), conflicts=new Set(), rejected=[];
 const str=v=>typeof v==="string"&&v.trim()?v.trim():null;
 const amount=v=>{if(typeof v==="number")return Number.isFinite(v)&&v>=0?v:null;if(typeof v==="string"&&/^\d+(?:\.\d{1,2})?$/.test(v.trim()))return Number(v);return null;};
 if(!Array.isArray(rows)||!mapping?.vin)throw Error("Feed rows and VIN mapping required");
 if(!["USD"].includes(request.currency)||!["mi","km"].includes(request.mileageUnit))throw Error("Explicit units required");
 for(let i=0;i<rows.length;i++){
  const row=rows[i];if(!row||typeof row!=="object"){rejected.push({index:i,reason:"invalid_row"});continue;}
  const field=k=>mapping[k]?row[mapping[k]]:null;
  const vin=(str(field("vin"))||"").toUpperCase();
  if(!vinValid(vin)){rejected.push({index:i,reason:"invalid_us_vin"});continue;}
  const miles=amount(field("mileage")), price=amount(field("price")), year=amount(field("year")), state=(str(field("status"))||"").toLowerCase();
  const availability=["available","in_stock","instock"].includes(state)?"available":state==="sold"?"sold":"unknown";
  const listing=str(field("listingUrl"));
  const photos=field("photos");
  const photoUrls=source.photoDisplay===true&&Array.isArray(photos)?[...new Set(photos.filter(v=>typeof v==="string"&&/^https:\/\/[a-z0-9.-]+\/[^\s]*$/i.test(v)))].slice(0,50):[];
  const r={photoUrls,sourceId:source.sourceId,dealerId:source.dealerId,vin,stockNumber:str(field("stock")),year:Number.isInteger(year)&&year>=1981&&year<=2100?year:null,make:str(field("make")),model:str(field("model")),trim:str(field("trim")),condition:["new","used","cpo"].includes((str(field("condition"))||"").toLowerCase())?str(field("condition")).toLowerCase():null,price:price>0?price:null,currency:price>0?"USD":null,mileageMi:miles===null?null:Math.round(request.mileageUnit==="km"?miles/1.609344:miles),availability,listingUrl:listing&&/^https:\/\/[a-z0-9.-]+(?:\/[^\s]*)?$/i.test(listing)?listing:null,observedAt:request.observedAt,sourceUrl:request.url,adapterVersion:"feed-v0.2"};
  if(conflicts.has(vin))continue;
  if(accepted.has(vin)&&JSON.stringify(accepted.get(vin))!==JSON.stringify(r)){accepted.delete(vin);conflicts.add(vin);rejected.push({index:i,reason:"duplicate_conflict"});}else accepted.set(vin,r);
 }
 return {sourceId:source.sourceId,observedAt:request.observedAt,records:[...accepted.values()],rejected,received:rows.length,status:accepted.size?"observed":rows.length?"invalid_feed":"unexplained_zero",completeSnapshot:false};
}

function updateObservations(previous, batch, now, staleHours=24) {
 if(!Number.isFinite(Date.parse(now))||!Number.isFinite(staleHours)||staleHours<=0)throw Error("Invalid clock or freshness threshold");
 const key=r=>JSON.stringify([r.sourceId,r.dealerId,r.vin]);
 const records=new Map(previous.map(r=>[key(r),{...r}]));
 if(batch.status==="observed")for(const r of batch.records){if(r.sourceId!==batch.sourceId||!vinValid(r.vin)||!Number.isFinite(Date.parse(r.observedAt))||Date.parse(r.observedAt)>Date.parse(now))throw Error("Invalid observation");const old=records.get(key(r));if(!old||Date.parse(r.observedAt)>Date.parse(old.observedAt))records.set(key(r),{...r});}
 return [...records.values()].map(r=>({...r,freshness:Date.parse(now)-Date.parse(r.observedAt)>staleHours*3600000?"stale":"fresh",displayEligible:false}));
}

function healthSummary(records, batches, now, staleHours=24) {
 const observed=updateObservations(records,{status:"no_update",records:[]},now,staleHours);
 const statuses={};for(const b of batches)statuses[b.status]=(statuses[b.status]||0)+1;
 return {observations:observed.length,uniqueVins:new Set(observed.map(r=>r.vin)).size,fresh:observed.filter(r=>r.freshness==="fresh").length,stale:observed.filter(r=>r.freshness==="stale").length,sourceStatuses:statuses,productionDisplayEnabled:false};
}
export {vinValid,approvedSource,importFeed,updateObservations,healthSummary};
