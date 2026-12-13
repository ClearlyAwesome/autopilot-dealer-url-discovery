// Preserve source photo order, enforce exact VIN and licensed photo display.
export function enrichGallery(vehicle, galleries) {
 if(!vehicle?.vin)throw Error("VIN required");
 const photos=[],seen=new Set();
 for(const g of galleries){
  if(g.vin!==vehicle.vin||g.photoDisplay!==true||!g.evidenceRef)continue;
  for(const p of g.photos||[]){
   if(p.verified!==true||typeof p.url!=="string")continue;
   let u;try{u=new URL(p.url)}catch{continue}
   if(u.protocol!=="https:"||u.username||u.password||/placeholder|no[-_]?image|stock[-_]?photo/i.test(u.pathname))continue;
   const key=p.contentHash||u.origin+u.pathname;
   if(seen.has(key))continue;seen.add(key);photos.push({url:u.href,sourceId:g.sourceId});
  }
 }
 return {...vehicle,photos,photoCount:photos.length};
}
