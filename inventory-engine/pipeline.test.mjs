import {vinValid,approvedSource,importFeed,updateObservations,healthSummary} from './pipeline.mjs';
import assert from 'node:assert/strict';
const registry=[{"sourceId":"fixture","dealerId":"synthetic","status":"approved","kind":"dealer_feed","evidenceRef":"synthetic-test-only","approvedBy":"fixture","consumerDisplay":true,"automatedCollection":true,"urls":["https://example.invalid/feed"],"expiresAt":"2027-01-01T00:00:00Z"}],request={"sourceId":"fixture","url":"https://example.invalid/feed","observedAt":"2026-12-11T00:00:00Z","currency":"USD","mileageUnit":"km"},mapping={"vin":"VIN","price":"Price","mileage":"Odometer","status":"Status","year":"Year"},row={"VIN":"1M8GDM9AXKP042788","Price":"21000","Odometer":"16093.44","Status":"available","Year":"1989"};
const denied=(f)=>{try{f();return false}catch{return true}};
const tests=[["checksum",()=>vinValid(row.VIN)&&!vinValid("1M8GDM9A1KP042788")],
["scope",()=>denied(()=>approvedSource(registry,"fixture","https://example.invalid/other",request.observedAt))],
["expiry",()=>denied(()=>approvedSource(registry,"fixture",request.url,"2027-01-02T00:00:00Z"))],
["rights",()=>denied(()=>approvedSource([{...registry[0],consumerDisplay:false}],"fixture",request.url,request.observedAt))],
["unknown",()=>denied(()=>approvedSource([],"fixture",request.url,request.observedAt))],
["feed",()=>{const b=importFeed([row],mapping,registry,request);return b.records[0].price===21000&&b.records[0].mileageMi===10000&&!b.completeSnapshot}],
["invalid",()=>importFeed([{...row,VIN:"INVALID"}],mapping,registry,request).rejected.length===1],
["duplicate",()=>importFeed([row,row],mapping,registry,request).records.length===1],
["conflict",()=>importFeed([row,{...row,Price:"22000"}],mapping,registry,request).records.length===0],
["empty",()=>importFeed([],mapping,registry,request).status==="unexplained_zero"],
["stale",()=>{const b=importFeed([row],mapping,registry,request);const p=updateObservations([],b,request.observedAt);const q=updateObservations(p,{status:"blocked",records:[]},"2026-12-13T00:00:00Z");return q.length===1&&q[0].freshness==="stale"&&!q[0].displayEligible}],
["late",()=>{const b=importFeed([row],mapping,registry,request);const p=updateObservations([],b,request.observedAt);const old={...b,records:b.records.map(r=>({...r,observedAt:"2026-12-10T00:00:00Z",price:1}))};return updateObservations(p,old,request.observedAt)[0].price===21000}],
["health",()=>healthSummary(importFeed([row],mapping,registry,request).records,[{status:"blocked"}],request.observedAt).sourceStatuses.blocked===1]];
for(const [name,f] of tests){assert.ok(f(),name);console.log('PASS '+name);}
