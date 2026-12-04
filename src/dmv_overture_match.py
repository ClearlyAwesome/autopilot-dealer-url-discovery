"""Cross-match licensing candidates against Overture; never promote automatically."""
import csv,json
from pathlib import Path
from collections import defaultdict,Counter
from national_compare import norm,host

def state(v): return (v or '').upper().removeprefix('US-')
def key(name,city,region): return (norm(name),norm(city),state(region))
def main():
    base=Path('expansion')
    index=defaultdict(list)
    with (base/'overture-us-candidates.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            k=key(r.get('name'),r.get('city'),r.get('state'))
            if all(k): index[k].append(r)
    counts=Counter()
    with Path('dmv-staging/retail-reconciliation.csv').open(encoding='utf-8-sig',newline='') as f, (base/'dmv-overture-review.csv').open('w',encoding='utf-8',newline='') as out:
        reader=csv.DictReader(f)
        writer=csv.DictWriter(out,fieldnames=reader.fieldnames+['overture_match','overture_source_id','overture_website','overture_provenance','overture_release']);writer.writeheader()
        for r in reader:
            if r['reconciliation'] not in ('website_discovery','website_review'): continue
            matches=index.get(key(r['name'],r['city'],r['state']),[])
            exact=[m for m in matches if norm(r['address']) and norm(r['address'])==norm(m.get('street'))]
            m=exact[0] if len(exact)==1 else {}
            status='address_name_match_website_review' if m and host(m.get('website')) else 'address_name_match_no_website' if m else 'ambiguous_review' if matches else 'no_match'
            counts[status]+=1
            writer.writerow(dict(r,overture_match=status,overture_source_id=m.get('source_id',''),overture_website=m.get('website',''),overture_provenance=m.get('provenance',''),overture_release=m.get('release','')))
    report=dict(counts);report['production_changed']=False
    (base/'dmv-overture-progress.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__': main()
