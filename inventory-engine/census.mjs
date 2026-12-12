function parseCSV(input) {
 const rows=[]; let row=[], cell="", quoted=false;
 for(let i=0;i<input.length;i++){const c=input[i];if(quoted){if(c==='"'){if(input[i+1]==='"'){cell+='"';i++;}else quoted=false;}else cell+=c;}else if(c==='"'&&cell==="")quoted=true;else if(c===','){row.push(cell);cell="";}else if(c==='\n'){row.push(cell.replace(/\r$/,""));rows.push(row);row=[];cell="";}else cell+=c;}
 if(quoted)throw Error("Unclosed CSV field"); if(row.length||cell){row.push(cell);rows.push(row);}
 const header=rows.shift()?.map(x=>x.replace(/^\uFEFF/,""))||[];if(new Set(header).size!==header.length)throw Error("Duplicate headers");
 return rows.filter(r=>r.some(Boolean)).map((r,i)=>{if(r.length!==header.length)throw Error("Malformed CSV row "+(i+2));return Object.fromEntries(header.map((h,j)=>[h,r[j]]));});
}

function urlInfo(raw, website, kind) {
 try {
  const parse=s=>{const m=/^https?:\/\/([a-z0-9.-]+)(\/[^?#\s]*)?(\?[^#\s]*)?(?:#[^\s]*)?$/i.exec(s);if(!m||!m[1].includes("."))throw Error("URL");return {host:m[1].toLowerCase().replace(/^www\./,""),path:m[2]||"/",query:m[3]||""};};
  const u=parse(raw),w=parse(website);
  if(u.host!==w.host)return {bucket:"invalid_or_cross_host",shape:"unknown"};
  const p=decodeURIComponent(u.path).toLowerCase().replace(/\/+$/,"")||"/";
  if(/(?:^|[^a-z0-9])[a-hj-npr-z0-9]{17}(?:$|[^a-z0-9])/i.test(p)&&/\d/.test(p)||/\/(?:vehicle-details|vehicle-detail|vehicledetails|vdp|detail|details)\b/.test(p)||/\/(?:new|used|certified)[-/](?:19|20)\d{2}\b/.test(p)||/[?&](vin|stock|stocknumber|vehicleid)=/i.test(u.query))return {bucket:"likely_vehicle_detail",shape:"unknown"};
  if(/(?:research|model-overview|specials|lease|finance|service|parts|certified|cpo|under[-_/]?\d|[0-9]{4}[-_/]|gas-mileage|in-transit)/.test(p))return {bucket:"likely_partial_or_noninventory",shape:"unknown"};
  if(u.query)return {bucket:"query_review",shape:"unknown"};
  let shape="other";
  if(/^\/search(?:new|used)\.aspx$/.test(p))shape="search_aspx";
  else if(/^\/(?:new|used)-inventory(?:\/index\.htm)?$/.test(p))shape="inventory_index";
  else if(/^\/inventory\/(?:new|used)$/.test(p))shape="inventory_slash";
  else if(/^\/(?:new|used)-vehicles$/.test(p))shape="vehicles_slug";
  else if(/^\/(?:new|used|pre-owned)(?:-cars|-vehicles|-inventory)?$/.test(p))shape="generic_category";
  else if(/^\/(?:inventory|vehicles|cars-for-sale)$/.test(p))shape="generic_inventory";
  if(kind==="new"&&/(?:^|\/)used\b|searchused|pre-owned/.test(p)||kind==="used"&&/(?:^|\/)new\b|searchnew/.test(p))return {bucket:"condition_mismatch",shape};
  return {bucket:shape==="other"?"manual_review":"category_candidate",shape,host:u.host,url:raw.split("#")[0]};
 }catch{return {bucket:"invalid_or_cross_host",shape:"unknown"};}
}

function census(rows) {
 const counts={},shapes={},hosts=new Set(),ids=new Set(),eligible=new Map(),urls=new Set();let rowsWithUrls=0,rawUrls=0,missingId=0,duplicateIdRows=0;
 const add=(obj,k)=>obj[k]=(obj[k]||0)+1;
 for(const row of rows){const id=(row["Source ID"]||"").trim(),website=(row.Website||"").trim();const has=["New Inventory URL","Used Inventory URL"].some(k=>row[k]?.trim());if(!has)continue;rowsWithUrls++;if(!id)missingId++;else if(ids.has(id))duplicateIdRows++;else ids.add(id);
 for(const [kind,k] of [["new","New Inventory URL"],["used","Used Inventory URL"]]){const raw=row[k]?.trim();if(!raw)continue;rawUrls++;const r=urlInfo(raw,website,kind);add(counts,r.bucket);add(shapes,r.shape);if(r.bucket==="category_candidate"&&id){hosts.add(r.host);urls.add(r.url);const key=id+"|"+r.host;const x=eligible.get(key)||{dealerId:id,host:r.host,shape:r.shape,urls:[],access:"unknown"};if(!x.urls.includes(r.url))x.urls.push(r.url);eligible.set(key,x);}}
 }
 const byHost=new Map(),groups=new Map();for(const x of eligible.values()){if(!byHost.has(x.host))byHost.set(x.host,x);}
 for(const x of [...byHost.values()].sort((a,b)=>a.host.localeCompare(b.host))){if(!groups.has(x.shape))groups.set(x.shape,[]);groups.get(x.shape).push(x);}
 const cohort=[];while(cohort.length<100&&[...groups.values()].some(g=>g.length)){for(const g of groups.values()){if(g.length&&cohort.length<100)cohort.push(g.shift());}}
 return {summary:{totalCsvRows:rows.length,rowsWithUrls,rawUrls,distinctSourceIds:ids.size,missingId,duplicateIdRows,categoryCandidateHosts:hosts.size,distinctCandidateUrls:urls.size,candidateDealerHostPairs:eligible.size,buckets:counts,routeShapes:shapes,pilotCandidateCount:cohort.length,verifiedWebsiteProviders:0,authorizationEstablished:0},cohort};
}
export {parseCSV,urlInfo,census};
