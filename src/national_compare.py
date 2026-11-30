import csv
import glob
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

def norm(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())

def host(s):
    try:
        s = (s or '').strip()
        return (urlsplit(s if '://' in s else 'https://' + s).hostname or '').removeprefix('www.').lower()
    except ValueError:
        return ''

def rows(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)

def main():
    existing = [r for p in glob.glob('data/dealers-*.csv') for r in rows(p)]
    if not existing:
        raise RuntimeError('Existing directory missing')
    hosts = {host(r.get('Website')) for r in existing} - {''}
    names = {norm(r.get('Dealership')) for r in existing} - {''}
    ids = set()
    location_keys = set()
    counts = Counter()
    states = Counter()
    base = Path('expansion')
    fields = ['Source ID','Dealership','Website','Address','City','State','ZIP','Country','Phone','Email','Role','Email Source URL','Email Evidence','Contact Form URL','New Inventory URL','Used Inventory URL','Lease Specials URL','Verification','Checked At UTC','Status','Notes','Source Release','Source Provenance']
    with (base/'review-queue.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows(base/'overture-us-candidates.csv'):
            sid = r.get('source_id')
            if not sid or sid in ids:
                counts['duplicate_or_missing_source_id'] += 1
                continue
            ids.add(sid)
            h = host(r.get('website'))
            n = norm(r.get('name'))
            if not n:
                counts['missing_name'] += 1
                continue
            state = (r.get('state') or '').upper().removeprefix('US-')
            zip_code = (r.get('zip') or '').strip()[:5]
            street = norm(r.get('street'))
            key = (n, street, norm(r.get('city')), state, zip_code)
            if street and state and (zip_code or key[2]):
                if key in location_keys:
                    counts['duplicate_candidate_location'] += 1
                    continue
                location_keys.add(key)
            status = 'possible_existing_match' if h in hosts or n in names else 'candidate_with_website' if h else 'candidate_needs_website'
            counts[status] += 1
            states[state or 'unknown'] += 1
            w.writerow({'Source ID':'overture:'+sid,'Dealership':r.get('name'),'Website':r.get('website'),'Address':r.get('street'),'City':r.get('city'),'State':state,'ZIP':zip_code,'Country':r.get('country'),'Phone':r.get('phone'),'Email':r.get('email'),'Email Evidence':'Overture source; unverified' if r.get('email') else '', 'Verification':'candidate_unverified','Status':status,'Source Release':r.get('release'),'Source Provenance':r.get('provenance')})
    p=base/'progress.json'
    report=json.loads(p.read_text())
    report.update(existing_records=len(existing),review_counts=dict(counts),state_counts=dict(states),production_queue_changed=False)
    p.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
