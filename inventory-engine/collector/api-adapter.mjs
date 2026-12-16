import {ingestSnapshot} from '../ingest.mjs';
// Only previously obtained payloads with verified source permissions.
const mapping={vin:'vin',stock:'stock',year:'year',make:'make',model:'model',trim:'trim',price:'price',mileage:'mileage',condition:'condition',status:'status',listingUrl:'url',photos:'photos'};
export function photoUrls(...inputs){
 const out=new Set();
 function walk(v,depth=0){
  if(depth>5||out.size>=50)return;
  if(Array.isArray(v)){for(const x of v)walk(x,depth+1);return;}
  if(v&&typeof v==='object'){for(const k of ['url','src','contentUrl','imageUrl','image_url','full','large','original','primaryImageUrl','images','photos','gallery'])if(Object.hasOwn(v,k))walk(v[k],depth+1);return;}
  if(typeof v!=='string')return;
  try{const u=new URL(v);if(u.protocol==='https:'&&!u.username&&!u.password&&!/placeholder|no[-_]?image|coming[-_]?soon|stock[-_]?photo/i.test(u.pathname))out.add(v);}catch{}
 }
 for(const x of inputs)walk(x);
 return [...out].slice(0,50);
}
export function adaptIrvine(payload){
 if(!Array.isArray(payload?.items)||!Number.isInteger(payload?.pagination?.page))throw Error('Unexpected Irvine schema');
 return payload.items.map(v=>({vin:v.vin,stock:v.stockNo,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.pricing?.salePrice??v.pricing?.internetPrice,mileage:v.mileage,condition:v.isNew===true?'new':v.isNew===false?'used':null,status:v.isSold===false?'available':v.isSold===true?'sold':'unknown',photos:photoUrls(v.media?.primaryImageUrl,v.media?.images,v.media?.photos,v.media?.gallery)}));
}
export function adaptOleBen(payload){
 const rows=Array.isArray(payload)?payload:payload?.vehicles;
 if(!Array.isArray(rows))throw Error('Unexpected Ole Ben schema');
 return rows.map(v=>({vin:v.vin,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.price,mileage:v.mileage,url:v.url,status:'unknown',photos:photoUrls(v.photos,v.images)}));
}
function condition(v){const s=typeof v==='string'?v.toLowerCase().trim():'';return ['n','new'].includes(s)?'new':['u','used','pre-owned'].includes(s)?'used':s==='cpo'?'cpo':null;}
export function adaptReedGraff(payload,dealerId){
 if(!Array.isArray(payload)||!dealerId)throw Error('Reed Graff dealer scope required');
 return payload.filter(v=>String(v.dealer_id)===String(dealerId)).map(v=>({vin:v.vin,stock:v.stock,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.current_price,mileage:v.mileage,condition:condition(v.new_used),status:v.sold_at?'sold':v.active===true?'available':'unknown',photos:photoUrls(v.photos)}));
}
export function adaptRemora(payload){
 const rows=Array.isArray(payload?.vehicles)?payload.vehicles:Array.isArray(payload?.results)?payload.results:Array.isArray(payload?.data)?payload.data:Array.isArray(payload?.items)?payload.items:Array.isArray(payload?.listings)?payload.listings:null;
 if(!rows)throw Error('Unexpected Remora schema');
 return rows.map(v=>({vin:v.vin,stock:v.stock_number,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.price_currency==='USD'?v.price:null,mileage:v.mileage,condition:condition(v.condition),status:['available','in_stock','instock'].includes(String(v.availability).toLowerCase())?'available':String(v.availability).toLowerCase()==='sold'?'sold':'unknown',url:v.url,photos:photoUrls(v.images)}));
}
export function ingestApiPage(registry,request,provider,payload){
 const source=registry.find(s=>s.sourceId===request.sourceId);
 const adapters={irvine:adaptIrvine,'ole-ben':adaptOleBen,remora:adaptRemora,'reed-graff':p=>adaptReedGraff(p,source?.providerDealerId)};
 if(!Object.hasOwn(adapters,provider))throw Error('Provider schema not yet verified');
 return ingestSnapshot(registry,request,{status:200,format:'feed',body:adapters[provider](payload),mapping});
}
// Remora: recognize documented read interface, never infer an endpoint or execute lead actions.
export function remoraReadOperations(spec){
 if(!String(spec?.openapi||'').startsWith('3.'))throw Error('OpenAPI 3 required');
 return Object.entries(spec.paths||{}).flatMap(([path,methods])=>['get','post'].flatMap(method=>{
 const op=methods?.[method];return ['search_inventory','searchInventory'].includes(op?.operationId)?[{path,method,operationId:op.operationId,parameters:op.parameters||[]}]:[];
 }));
}
