"""Read-only retail licensing reconciliation; preserve every source row."""
import csv, glob, json, re
from collections import Counter, defaultdict
from pathlib import Path
from dmv_normalize import norm

def key(r):
    return tuple(norm(r.get(k)) for k in ('state','city','name'))

def location(r):
    return tuple(norm(r.get(k)) for k in ('state','city','address'))

def classify(r, names, addresses, seen):
    k=key(r); loc=location(r)
    if not all(k) or not all(loc): return 'incomplete_identity'
    if r.get('matched_row') or k in names: return 'existing_name_review'
    if loc in addresses: return 'existing_address_review'
    identity=(k,loc)
    if identity in seen: return 'duplicate_license_review'
    seen.add(identity)
    return 'website_review' if r.get('website') else 'website_discovery'

def main():
    out=Path('dmv-staging')
    names=set(); addresses=set()
    for p in glob.glob('data/dealers-*.csv'):
        with open(p,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                row=dict(state=r.get('State'),city=r.get('City'),name=r.get('Dealership'),address=r.get('Address') or r.get('Street Address'))
                k=key(row); loc=location(row)
                if all(k): names.add(k)
                if all(loc): addresses.add(loc)
    counts=Counter(); seen=set()
    with (out/'classified.csv').open(encoding='utf-8',newline='') as f, (out/'retail-reconciliation.csv').open('w',encoding='utf-8',newline='') as dest:
        reader=csv.DictReader(f)
        writer=csv.DictWriter(dest,fieldnames=reader.fieldnames+['reconciliation']); writer.writeheader()
        for r in reader:
            if r['classification']!='retail_candidate_review': continue
            result=classify(r,names,addresses,seen)
            counts[result]+=1
            writer.writerow(dict(r,reconciliation=result))
    report=dict(counts); report['retail_rows']=sum(counts.values()); report['production_changed']=False
    (out/'retail-reconciliation.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=='__main__': main()
