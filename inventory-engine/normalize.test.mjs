import { normalizeInventory, classifyFetch } from './normalize.mjs';
import assert from 'node:assert/strict';
const s={"dealerId":"synthetic-dealer","access":"permitted_page","sourceUrl":"https://example.invalid/inventory"}, t="2026-12-11T00:00:00Z", fixture={"@graph":[{"@type":"Car","vehicleIdentificationNumber":"1C6PJTAG4TL184605","vehicleModelDate":"2026","brand":{"name":"Jeep"},"model":"Gladiator","offers":{"price":"35000","priceCurrency":"USD"},"mileageFromOdometer":{"value":12,"unitCode":"SMI"}},{"vehicleIdentificationNumber":"BADVIN"}]};
const cases=[["normalize",()=>{const r=normalizeInventory(s,fixture,t);return r.records.length===1&&r.records[0].price===35000&&r.records[0].mileage===12&&r.diagnostics.invalidVin===1&&!r.completeSnapshot}],
["duplicate",()=>normalizeInventory(s,[fixture,fixture],t).diagnostics.duplicate===1],
["conflict",()=>normalizeInventory(s,[fixture,{"vehicleIdentificationNumber":"1C6PJTAG4TL184605",offers:{price:1,priceCurrency:"USD"}}],t).records.length===0],
["empty",()=>normalizeInventory(s,{},t).status==="unexplained_zero"],
["block",()=>classifyFetch(200,true)==="blocked_requires_permission"&&classifyFetch(403)==="blocked_requires_permission"],
["backoff",()=>classifyFetch(429)==="backoff"],
["permission",()=>{try{normalizeInventory({...s,access:"unknown"},fixture,t);return false}catch{return true}}]];
for (const [name,test] of cases) { assert.ok(test(),name); console.log('PASS '+name); }
