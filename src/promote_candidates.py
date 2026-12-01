"""Promote approved source candidates for research, not verified dealer status."""
import argparse
import csv
import glob
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

def norm(value):
    return re.sub(r'[^a-z0-9]', '', (value or '').lower())

def host(value):
    try:
        value=(value or '').strip()
        u=urlsplit(value if '://' in value else 'https://'+value)
        if u.scheme not in ('http','https') or u.username or u.password or u.port not in (None,80,443):
            return ''
        h=(u.hostname or '').lower().removeprefix('www.')
        if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,63}',h) or h.endswith(('.local','.internal')):
            return ''
        if h in {'facebook.com','instagram.com','yelp.com','google.com','linkedin.com','cars.com','autotrader.com'}:
            return ''
        return h
    except ValueError:
        return ''

def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--limit',type=int,default=1000)
    p.add_argument('--rights-approved',action='store_true')
    args=p.parse_args()
    existing=[r for f in sorted(glob.glob('data/dealers-*.csv')) for r in read(f)]
    if not existing: raise RuntimeError('Missing original directory')
    nums=[int(r['Sheet Row']) for r in existing]
    if len(set(nums))!=len(nums): raise RuntimeError('Duplicate existing IDs')
    ids={r.get('Source ID') for r in existing}
    hosts={host(r.get('Website')) for r in existing}-{''}
    names={norm(r.get('Dealership')) for r in existing}-{''}
    candidates=read('expansion/review-queue.csv')
    selected=[]
    next_id=max(nums)+1
    for r in candidates:
        if len(selected)>=max(0,min(args.limit,30000)): break
        h=host(r.get('Website')); n=norm(r.get('Dealership')); sid=r.get('Source ID')
        if r.get('Status')!='candidate_with_website' or not h or not n or not sid or sid in ids or h in hosts or n in names: continue
        if not r.get('City') or not r.get('State') or not r.get('Source Provenance'): continue
        provenance=r['Source Provenance'].lower()
        if 'foursquare' in provenance: continue
        if not ('cdla-permissive-2.0' in provenance or 'cc0-1.0' in provenance): continue
        r['Website']='https://'+h
        ids.add(sid); hosts.add(h); names.add(n)
        selected.append(dict(r,**{'Sheet Row':str(next_id+len(selected)),'Status':'unverified_research_candidate','Verification':'unverified_research_candidate'}))
    report={'existing':len(existing),'eligible_selected':len(selected),'rights_approved':args.rights_approved,'added':0}
    if args.rights_approved and selected:
        dest=Path('data')/('dealers-expansion-'+selected[0]['Sheet Row']+'.csv')
        with dest.open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(selected[0]));w.writeheader();w.writerows(selected)
        report['added']=len(selected)
    Path('expansion/promotion.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=='__main__': main()
