"""Promote approved source candidates for research, not verified dealer status."""
import argparse
import csv
import glob
import json
import re
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit

def norm(value):
    return re.sub(r'[^a-z0-9]', '', (value or '').lower())

def host(value):
    try:
        value=(value or '').strip()
        if value.startswith('//'): value='https:'+value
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

def recover_host(value):
    """Accept only a single unambiguous host across explicit URL values."""
    raw=(value or '').strip()
    direct=host(raw)
    if direct:
        return direct
    parts=[x for x in re.split(r'[;,\s]+',raw) if x]
    if len(parts)<2 or len(parts)>10:
        return ''
    parsed=[host(x) for x in parts]
    if all(parsed) and len(set(parsed))==1:
        return parsed[0]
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
    rejected=Counter()
    invalid_shapes=Counter()
    recovered=0
    next_id=max(nums)+1
    for r in candidates:
        if len(selected)>=max(0,min(args.limit,30000)): break
        h=recover_host(r.get('Website')); n=norm(r.get('Dealership')); sid=r.get('Source ID')
        reason = next((label for label, failed in [('not_website_candidate', r.get('Status')!='candidate_with_website'), ('invalid_host', not h), ('missing_identity', not n or not sid), ('existing_source_id', sid in ids), ('existing_host', h in hosts), ('existing_name', n in names)] if failed), None)
        if reason:
            rejected[reason]+=1
            if reason=='invalid_host':
                raw=(r.get('Website') or '').strip()
                shape='empty' if not raw else 'multiple_values' if re.search(r'[;,\\s]',raw) else 'other_invalid_or_excluded'
                invalid_shapes[shape]+=1
            continue
        if not r.get('City') or not r.get('State') or not r.get('Source Provenance'):
            rejected['missing_location_or_provenance']+=1
            continue
        provenance=r['Source Provenance'].lower()
        if 'foursquare' in provenance:
            rejected['excluded_foursquare']+=1
            continue
        if not ('cdla-permissive-2.0' in provenance or 'cc0-1.0' in provenance):
            rejected['license_not_explicitly_identified']+=1
            continue
        if not host(r.get('Website')):
            recovered+=1
        r['Website']='https://'+h
        ids.add(sid); hosts.add(h); names.add(n)
        selected.append(dict(r,**{'Sheet Row':str(next_id+len(selected)),'Status':'unverified_research_candidate','Verification':'unverified_research_candidate'}))
    report={'existing':len(existing),'eligible_selected':len(selected),'rights_approved':args.rights_approved,'added':0,'rejection_counts':dict(rejected),'invalid_website_shapes':dict(invalid_shapes),'format_recovered_eligible':recovered}
    if args.rights_approved and selected:
        dest=Path('data')/('dealers-expansion-'+selected[0]['Sheet Row']+'.csv')
        with dest.open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(selected[0]));w.writeheader();w.writerows(selected)
        report['added']=len(selected)
    Path('expansion/promotion.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=='__main__': main()
