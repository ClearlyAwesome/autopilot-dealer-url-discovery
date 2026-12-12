function normalizeInventory(source, payload, observedAt) {
  if (!source || typeof source.dealerId !== "string" || !source.dealerId.trim() || !["authorized_feed","permitted_page"].includes(source.access) || typeof source.sourceUrl !== "string" || !/^https?:\/\//i.test(source.sourceUrl)) throw new Error("Approved source identity required");
  if (!Number.isFinite(Date.parse(observedAt))) throw new Error("Observation timestamp required");
  const results = new Map(), conflicts = new Set();
  let invalidVin = 0, candidates = 0, duplicate = 0;
  const str = x => typeof x === "string" && x.trim() ? x.trim() : null;
  const num = x => (typeof x === "number" || (typeof x === "string" && /^\d+(\.\d+)?$/.test(x.trim()))) && Number.isFinite(Number(x)) && Number(x) >= 0 ? Number(x) : null;
  const walk = x => {
    if (Array.isArray(x)) { x.forEach(walk); return; }
    if (!x || typeof x !== "object") return;
    if (Object.hasOwn(x,"vehicleIdentificationNumber")) {
      candidates++;
      const vin = (str(x.vehicleIdentificationNumber)||"").toUpperCase();
      if (!/^[A-HJ-NPR-Z0-9]{17}$/.test(vin)) invalidVin++;
      else {
        const offer = Array.isArray(x.offers) ? (x.offers.length === 1 ? x.offers[0] : null) : x.offers;
        const mileage = x.mileageFromOdometer;
        const currency = str(offer?.priceCurrency);
        const url = str(x.url) || str(offer?.url);
        const conditionValue=str(offer?.itemCondition)||str(x.itemCondition)||"";
        const condition=/^(?:https?:\/\/schema\.org\/)?NewCondition$/i.test(conditionValue)?"new":/^(?:https?:\/\/schema\.org\/)?UsedCondition$/i.test(conditionValue)?"used":null;
        const photoValues=Array.isArray(x.image)?x.image:[x.image];
        const photoUrls=[...new Set(photoValues.map(v=>str(v)||str(v?.contentUrl)||str(v?.url)).filter(v=>v&&/^https:\/\/[a-z0-9.-]+\/[^\s]*$/i.test(v)))].slice(0,50);
        const row = {condition,photoUrls,dealerId:source.dealerId,vin,stockNumber:str(x.sku),year:num(x.vehicleModelDate),make:str(x.brand?.name)||str(x.brand),model:str(x.model),trim:str(x.vehicleConfiguration),price:currency==="USD"?num(offer?.price):null,currency:currency==="USD"?"USD":null,mileage:["SMI","MI","mi"].includes(mileage?.unitCode)||mileage?.unitText==="miles"?num(mileage?.value):null,listingUrl:url&&/^https?:\/\//i.test(url)?url:null,availability:str(offer?.availability),sourceUrl:source.sourceUrl,observedAt,adapterVersion:"jsonld-v0.1"};
        if(conflicts.has(vin)) duplicate++;
        else if(results.has(vin)){duplicate++;if(JSON.stringify(results.get(vin))!==JSON.stringify(row)){results.delete(vin);conflicts.add(vin);}}
        else results.set(vin,row);
      }
    }
    for (const value of Object.values(x)) if(value && typeof value==="object") walk(value);
  };
  walk(payload);
  return {status:results.size?"observed":candidates?"no_valid_records":"unexplained_zero",records:[...results.values()],diagnostics:{candidates,invalidVin,duplicate,conflictingVins:conflicts.size},completeSnapshot:false};
}

function classifyFetch(status, challenge=false) {
 if (challenge || [401,403,451].includes(status)) return "blocked_requires_permission";
 if(status===429) return "backoff";
 if(status>=200&&status<300) return "parse_candidate";
 return "fetch_failed";
}

export { normalizeInventory, classifyFetch };
