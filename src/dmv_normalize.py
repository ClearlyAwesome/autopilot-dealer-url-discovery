"""Preserve every licensing row; stage retail candidates for source review."""
import csv, json, re, glob, calendar
from datetime import date, datetime
from pathlib import Path
from collections import Counter, defaultdict

def norm(s):
    return re.sub(r'[^a-z0-9]', '', str(s or '').lower())

def pick(row, *names):
    return next((row[norm(n)] for n in names if row.get(norm(n))), '')

# NY DMV official business-type dictionary: https://data.ny.gov/Transportation/Facilities-Licensed-by-the-Department-of-Motor-Veh/nhjr-rpi2
NY_RETAIL={'DLN','DLU','DLQ'}
NY_OTHER=set('DIA DIS DLB DLS DLW ISD ISF ISP IVC MCC RS RSB SCC SCP SLP TRS YTB ATV ABK'.split())

def expiry_date(value):
    for fmt in ('%Y-%m-%d','%m/%d/%Y','%Y-%m-%dT%H:%M:%S.%f','%Y-%m-%dT%H:%M:%S','%m/%Y','%Y-%m','%m%Y'):
        try:
            d=datetime.strptime(value.strip(),fmt).date()
            if fmt in ('%m/%Y','%Y-%m','%m%Y'):
                d=d.replace(day=calendar.monthrange(d.year,d.month)[1])
            return d
        except ValueError: pass
    return None

def classify(state,typ,status,expiry,today=None):
    today=today or date.today()
    end=expiry_date(expiry)
    if (end and end<today) or re.search(r'inactive|expired|revoked|suspended|closed',status.lower()):
        return 'inactive'
    if state.upper()=='NY':
        code=typ.strip().upper()
        if code in NY_OTHER: return 'other_automotive'
        if code in NY_RETAIL: return 'retail_candidate_review' if end else 'review_required'
    t=typ.lower()
    if re.search(r'wholesale|repair|inspection|salvage|dismantl|motorcycle',t): return 'other_automotive'
    if re.search(r'dealer|dealership',t): return 'retail_candidate_review'
    return 'review_required'

def main():
    out=Path('dmv-staging')
    index=defaultdict(list)
    for p in glob.glob('data/dealers-*.csv'):
        with open(p,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                index[(norm(r.get('Dealership')),norm(r.get('City')),norm(r.get('State')))].append(r)
    counts=Counter()
    fields=['state','name','city','zip','address','license_type','license_status','classification','matched_row','website','source_file','source_row','raw_json']
    with (out/'classified.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for p in sorted(out.glob('??.csv')):
            with p.open(encoding='utf-8-sig',newline='') as source:
                for i,raw in enumerate(csv.DictReader(source),2):
                    r={norm(k):v for k,v in raw.items() if k}
                    name=pick(r,'business name','facility name','licensee name','name','dba','doing business as','businessname')
                    city=pick(r,'city','business city','facility city')
                    typ=pick(r,'license type','facility type','business type','license category','type','facility type description')
                    status=pick(r,'license status','status')
                    counts['type:'+p.stem+':'+typ[:100]]+=1
                    expiry=pick(r,'license expiration','expiration date')
                    classification=classify(p.stem,typ,status,expiry)
                    matches=index.get((norm(name),norm(city),norm(p.stem)),[]) if name and city else []
                    match=matches[0] if len(matches)==1 else {}
                    counts[classification]+=1
                    counts['matched_existing']+=bool(match)
                    w.writerow(dict(state=p.stem,name=name,city=city,zip=pick(r,'zip','zip code','postal code','facility zip code'),address=pick(r,'address','street address','business address','facility address','facility street'),license_type=typ,license_status=status,classification=classification,matched_row=match.get('Sheet Row',''),website=match.get('Website','') or pick(r,'website','web site','url'),source_file=p.name,source_row=i,raw_json=json.dumps(raw,ensure_ascii=False)))
    (out/'classification-progress.json').write_text(json.dumps(dict(counts),indent=2))
    print(json.dumps(dict(counts)))
if __name__=='__main__': main()
