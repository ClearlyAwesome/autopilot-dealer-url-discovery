import assert from 'node:assert/strict';
import {enrichGallery} from './gallery.mjs';
const vin="2T3P1RFVXPW362703", a="https://example.invalid/a.jpg",b="https://example.invalid/b.jpg";
const g={vin,photoDisplay:true,evidenceRef:"fixture",sourceId:"fixture",photos:[{url:a,verified:true},{url:b,verified:true},{url:a+"?resize=1",verified:true},{url:"https://example.invalid/broken.jpg",verified:false}]};
assert.deepEqual(enrichGallery({vin},[g]).photos.map(x=>x.url),[a,b]);
assert.equal(enrichGallery({vin},[{...g,photoDisplay:false}]).photoCount,0);
assert.equal(enrichGallery({vin},[{...g,vin:"other"}]).photoCount,0);
console.log("PASS gallery ordering, deduplication, VIN matching and permissions");
