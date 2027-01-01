import {approvedSource,importFeed,updateObservations,healthSummary} from './pipeline.mjs';
import {normalizeInventory,classifyFetch} from './normalize.mjs';

// Offline adapter: parse explicitly supplied, authorized HTML only. No requests.
function extractJsonLd(html) {
 if(typeof html!=='string'||html.length>5_000_000)throw Error('HTML missing or too large');
 const documents=[];let malformed=0;
 const pattern=/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
 for(const m of html.matchAll(pattern)){
   if(!/\btype\s*=\s*(?:"application\/ld\+json"|'application\/ld\+json'|application\/ld\+json)(?=\s|$)/i.test(m[1]))continue;
   try{documents.push(JSON.parse(m[2]));}catch{malformed++;}
 }
 return {documents,malformed};
}
function ingestSnapshot(registry,request,snapshot) {
 const s=approvedSource(registry,request.sourceId,request.url,request.observedAt);
 const base={sourceId:s.sourceId,observedAt:request.observedAt,completeSnapshot:false,records:[],rejected:[]};
 if(!snapshot||!Number.isInteger(snapshot.status)||snapshot.status<100||snapshot.status>599)throw Error('Recorded response status required');
 const html=snapshot.format==='html'&&typeof snapshot.body==='string'?snapshot.body:'';
 const challenge=snapshot.challenge===true||/<title[^>]*>\s*(?:just a moment|access denied|request blocked|attention required|verify you are human)/i.test(html);
 const status=classifyFetch(snapshot.status,challenge);
 if(status!=='parse_candidate')return {...base,status};
 if(snapshot.status!==200)return {...base,status:'unsupported_response'};
 if(snapshot.format==='feed'){
   if(!['dealer_feed','licensed_feed'].includes(s.kind))throw Error('Feed source scope required');
   return importFeed(snapshot.body,snapshot.mapping,registry,request);
 }
 if(snapshot.format!=='html'||s.kind!=='permitted_page')throw Error('Approved HTML source required');
 const {documents,malformed}=extractJsonLd(html);
 let normalized=normalizeInventory({dealerId:s.dealerId,access:'permitted_page',sourceUrl:request.url},documents,request.observedAt);
 // Use Extruct microdata as a conservative fallback when no JSON-LD VIN is present.
 if(!normalized.diagnostics.candidates && Array.isArray(snapshot.structured?.microdata)){
   normalized=normalizeInventory({dealerId:s.dealerId,access:'permitted_page',sourceUrl:request.url},snapshot.structured.microdata,request.observedAt);
 }
 const rows=normalized.records.map(r=>({VIN:r.vin,Stock:r.stockNumber,Year:r.year,Make:r.make,Model:r.model,Trim:r.trim,Condition:r.condition,Photos:r.photoUrls,Price:r.price,Mileage:r.mileage,URL:r.listingUrl,Status:/\/InStock$/i.test(r.availability||'')?'available':/\/SoldOut$/i.test(r.availability||'')?'sold':'unknown'}));
 // Merge independently extracted DOM fields only from the same approved snapshot.
 const hybrid=Array.isArray(snapshot.hybrid?.rows)?snapshot.hybrid.rows:[];
 const byVin=new Map(rows.map(r=>[r.VIN,r]));
 for(const h of hybrid){
   if(!h||typeof h.vin!=='string')continue;
   const candidate={VIN:h.vin,Year:h.year,Make:h.make,Model:h.model,Trim:h.trim,Condition:h.condition,Photos:h.images,Price:h.price,Mileage:h.mileage,Status:'unknown'};
   const old=byVin.get(h.vin);
   if(!old){byVin.set(h.vin,candidate);continue;}
   for(const [k,v] of Object.entries(candidate)){
     if(k==='Photos'){old.Photos=[...new Set([...(Array.isArray(old.Photos)?old.Photos:[]),...(Array.isArray(v)?v:[])])];continue;}
     if(old[k]==null||old[k]==='unknown'||old[k]==='')old[k]=v;
   }
 }
 const mapping={vin:'VIN',stock:'Stock',year:'Year',make:'Make',model:'Model',trim:'Trim',condition:'Condition',photos:'Photos',price:'Price',mileage:'Mileage',listingUrl:'URL',status:'Status'};
 const batch=importFeed([...byVin.values()],mapping,registry,{...request,currency:'USD',mileageUnit:'mi'});
 return {...batch,records:batch.records.map(r=>({...r,adapterVersion:'html-hybrid-v0.2'})),diagnostics:{...normalized.diagnostics,malformedJsonLd:malformed,parsedDocuments:documents.length},status:batch.records.length?'observed':malformed?'parse_error':normalized.diagnostics.candidates?'no_valid_records':'unexplained_zero'};
}
function processSnapshots(registry,items,previous,now) {
 if(!Array.isArray(items)||items.length>100)throw Error('Pilot limit: 100 snapshots');
 let records=previous;const batches=[];
 for(const {request,snapshot} of items){
  if(!Number.isFinite(Date.parse(request.observedAt))||Date.parse(request.observedAt)>Date.parse(now))throw Error('Invalid snapshot time');
  const batch=ingestSnapshot(registry,request,snapshot);
  batches.push(batch);
  records=updateObservations(records,batch,now);
 }
 return {records,batches,health:healthSummary(records,batches,now),productionDisplayEnabled:false};
}
export {extractJsonLd,ingestSnapshot,processSnapshots};
