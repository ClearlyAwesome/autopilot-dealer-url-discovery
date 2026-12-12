import {readdir,readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {parseCSV} from '../census.mjs';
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
const seenNew=new Set(),seenUsed=new Set();let unmatchedRows=0;
for(const row of parseCSV(await readFile('results/discoveries.csv','utf8'))){
 const id=row['Source ID']?.trim(), loc=locations.get(id),state=loc?.size===1?[...loc][0]:null;
 if(!state||!tally[state]){if(row['New Inventory URL']||row['Used Inventory URL'])unmatchedRows++;continue;}
 if(row['New Inventory URL']&&!seenNew.has(id)){tally[state].newUrlSourceIds++;seenNew.add(id);}
 if(row['Used Inventory URL']&&!seenUsed.has(id)){tally[state].usedUrlSourceIds++;seenUsed.add(id);}
}
console.log(JSON.stringify({notice:'Directory-reported geography, not verified dealership or live inventory coverage. No network access.',unmatchedRows,statesWithNewUrls:Object.values(tally).filter(x=>x.newUrlSourceIds>0).length,statesWithUsedUrls:Object.values(tally).filter(x=>x.usedUrlSourceIds>0).length,statesWithBothCategories:Object.values(tally).filter(x=>x.newUrlSourceIds>0&&x.usedUrlSourceIds>0).length,states:tally},null,2));
