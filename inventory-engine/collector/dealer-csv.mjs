import {parseCSV} from '../census.mjs';
import {ingestSnapshot} from '../ingest.mjs';
export function ingestDealerCSV(registry,request,csv,mapping){
 if(typeof csv!=='string'||Buffer.byteLength(csv,'utf8')>20_000_000)throw Error('Feed exceeds pilot file limit');
 const rows=parseCSV(csv);
 if(rows.length>10000)throw Error('Feed exceeds pilot row limit');
 if(!mapping||typeof mapping.vin!=='string'||!mapping.vin)throw Error('VIN column mapping required');
 if(rows.length&&!Object.hasOwn(rows[0],mapping.vin))throw Error('Mapped VIN column missing');
 const records=rows.map(row=>({...row,...(mapping.photos&&Object.hasOwn(row,mapping.photos)?{[mapping.photos]:row[mapping.photos].split('|').map(s=>s.trim()).filter(Boolean)}:{})}));
 return ingestSnapshot(registry,request,{status:200,format:'feed',body:records,mapping});
}
