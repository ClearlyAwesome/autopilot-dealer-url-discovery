"""Read-only national coverage and historical robots failure diagnostics."""
import csv, glob, json, re
from collections import Counter, defaultdict
from pathlib import Path

def rows(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)

def cause(note):
    n=note.lower()
    if '429' in n: return 'rate_limit'
    if re.search(r'robots_http_5\d\d',n): return 'server_error'
    if 'ssl' in n or 'certificate' in n: return 'tls'
    if 'name resolution' in n or 'getaddrinfo' in n or 'resolve' in n: return 'dns'
    if 'timeout' in n or 'timed out' in n: return 'timeout'
    if 'connection' in n: return 'connection'
    return 'unknown'

def main():
    states=defaultdict(Counter)
    latest={r['Sheet Row']:r for r in rows('results/audit.csv')}
    found={r['Sheet Row']:r for r in rows('results/discoveries.csv')}
    contacts={r['Sheet Row']:r for r in rows('results/contacts.csv')}
    failures=Counter()
    for r in latest.values():
        if r.get('Status')=='robots_unavailable':
            failures[cause(r.get('Notes',''))]+=1
    for p in glob.glob('data/dealers-*.csv'):
        for r in rows(p):
            k=r['Sheet Row']; s=states[(r.get('State') or 'unknown').upper()]
            s['directory_records']+=1
            for field in ('Website','New Inventory URL','Used Inventory URL','Lease Specials URL','Email','Contact Form URL'):
                s[field]+=bool(r.get(field) or found.get(k,{}).get(field) or contacts.get(k,{}).get(field))
    for state in 'AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split():
        states[state]['directory_records']+=0
    out={'robots_latest_failures':dict(failures),'states':dict(states),'national_license_denominator':None,'production_changed':False}
    Path('national-diagnostics').mkdir(exist_ok=True)
    Path('national-diagnostics/report.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out))
if __name__=='__main__': main()
