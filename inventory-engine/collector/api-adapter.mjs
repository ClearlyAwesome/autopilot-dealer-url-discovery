import {ingestSnapshot} from '../ingest.mjs';
// Only previously obtained payloads with verified source permissions.
const mapping={vin:'vin',stock:'stock',year:'year',make:'make',model:'model',trim:'trim',price:'price',mileage:'mileage',condition:'condition',status:'status',listingUrl:'url',photos:'photos'};
export function adaptIrvine(payload){
 if(!Array.isArray(payload?.items)||!Number.isInteger(payload?.pagination?.page))throw Error('Unexpected Irvine schema');
 return payload.items.map(v=>({vin:v.vin,stock:v.stockNo,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.pricing?.salePrice??v.pricing?.internetPrice,mileage:v.mileage,condition:v.isNew===true?'new':v.isNew===false?'used':null,status:v.isSold===false?'available':v.isSold===true?'sold':'unknown',photos:v.media?.primaryImageUrl?[v.media.primaryImageUrl]:[]}));
}
export function adaptOleBen(payload){
 const rows=Array.isArray(payload)?payload:payload?.vehicles;
 if(!Array.isArray(rows))throw Error('Unexpected Ole Ben schema');
 return rows.map(v=>({vin:v.vin,year:v.year,make:v.make,model:v.model,trim:v.trim,price:v.price,mileage:v.mileage,url:v.url,status:'unknown'}));
}
export function ingestApiPage(registry,request,provider,payload){
 const adapters={irvine:adaptIrvine,'ole-ben':adaptOleBen};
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
