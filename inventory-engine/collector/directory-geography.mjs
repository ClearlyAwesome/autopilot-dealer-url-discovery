import {readdir,readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {parseCSV,urlInfo} from '../census.mjs';
const states='AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split(' ');
const names='Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming'.split('|');
const stateCode=new Map(states.flatMap((s,i)=>[[s.toLowerCase(),s],[names[i].toLowerCase(),s]]));
const locations=new Map();
for(const file of (await readdir('data')).filter(x=>/^dealers-(?:\d+|expansion-\d+)\.csv$/.test(x)).sort()){
 const rows=parseCSV(await readFile(join('data',file),'utf8'));
 for(const row of rows){
  const id=row['Source ID']?.trim(), country=row.Country?.trim().toUpperCase(),state=stateCode.get(row.State?.trim().toLowerCase());
  if(!id)continue;
  const values=locations.get(id)||new Set();
  if(country&&!['US','USA','UNITED STATES','UNITED STATES OF AMERICA'].includes(country))values.add('NON_US');
  else if(state)values.add(state);
  locations.set(id,values);
 }
}
const tally=Object.fromEntries(states.map(s=>[s,{directorySourceIds:0,newUrlSourceIds:0,usedUrlSourceIds:0}]));
for(const v of locations.values())if(v.size===1&&tally[[...v][0]])tally[[...v][0]].directorySourceIds++;
const candidates=new Map();
const seenNew=new Set(),seenUsed=new Set();let unmatchedRows=0;
for(const row of parseCSV(await readFile('results/discoveries.csv','utf8'))){
 const id=row['Source ID']?.trim(), loc=locations.get(id),state=loc?.size===1?[...loc][0]:null;
 if(!state||!tally[state]){if(row['New Inventory URL']||row['Used Inventory URL'])unmatchedRows++;continue;}
 const key=state+":"+id;
 const entry=candidates.get(key)||{dealerId:id,state,dealership:row.Dealership,host:null,urls:{},access:"unknown"};
 for(const [kind,col] of [["new","New Inventory URL"],["used","Used Inventory URL"]]){
  const raw=row[col]?.trim();if(!raw)continue;
  const checked=urlInfo(raw,row.Website?.trim(),kind);
  if(checked.bucket!=="category_candidate"||(entry.host&&entry.host!==checked.host))continue;
  entry.host=checked.host;entry.urls[kind]=checked.url;
 }
 if(entry.host)candidates.set(key,entry);
 if(row['New Inventory URL']&&!seenNew.has(id)){tally[state].newUrlSourceIds++;seenNew.add(id);}
 if(row['Used Inventory URL']&&!seenUsed.has(id)){tally[state].usedUrlSourceIds++;seenUsed.add(id);}
}
console.log(JSON.stringify({notice:'Directory-reported geography, not verified dealership or live inventory coverage. No network access.',unmatchedRows,statesWithNewUrls:Object.values(tally).filter(x=>x.newUrlSourceIds>0).length,statesWithUsedUrls:Object.values(tally).filter(x=>x.usedUrlSourceIds>0).length,statesWithBothCategories:Object.values(tally).filter(x=>x.newUrlSourceIds>0&&x.usedUrlSourceIds>0).length,states:tally},null,2));

const chosen=[],usedHosts=new Set();
for(const state of states){
 const eligible=[...candidates.values()].filter(x=>x.state===state).sort((a,b)=>Object.keys(b.urls).length-Object.keys(a.urls).length||a.host.localeCompare(b.host));
 let count=0;
 for(const c of eligible){if(count===2)break;if(usedHosts.has(c.host))continue;usedHosts.add(c.host);chosen.push(c);count++;}
}
const report={notice:"Review candidates only. Directory geography and URL categories are unverified. No authorization implied.",candidateCount:chosen.length,stateCount:new Set(chosen.map(x=>x.state)).size,bothCategories:chosen.filter(x=>x.urls.new&&x.urls.used).length,candidates:chosen};
if(process.argv[2])await writeFile(process.argv[2],JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify({pilotCandidateCount:report.candidateCount,pilotStateCount:report.stateCount,pilotWithBothCategories:report.bothCategories}));
