"""Bounded archive-index pilot; historical URLs only, no dealer requests."""
import csv, json, time, urllib.request, urllib.parse
from pathlib import Path
from collections import Counter
from discover import url_clean, host, score

def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'AutoPilotDirectoryResearch/1.0'})
    with urllib.request.urlopen(req,timeout=25) as r:
        data=r.read(2_000_001)
    if len(data)>2_000_000: raise ValueError('response too large')
    return data.decode('utf-8')

def main():
    out=Path('archive-staging'); out.mkdir(exist_ok=True)
    with open('results/audit.csv',encoding='utf-8-sig',newline='') as f:
        latest={r['Sheet Row']:r for r in csv.DictReader(f)}
    domains={}
    for r in latest.values():
        if r.get('Status')!='robots_unavailable': continue
        u=url_clean(r.get('Website'))
        if u: domains.setdefault(host(u),r['Sheet Row'])
    index=json.loads(get('https://index.commoncrawl.org/collinfo.json'))[0]['cdx-api']
    if urllib.parse.urlsplit(index).hostname!='index.commoncrawl.org': raise ValueError('unexpected index host')
    counts=Counter(); seen=set()
    checkpoint=out/'completed-domains.json'
    completed=set(json.loads(checkpoint.read_text())) if checkpoint.exists() else set()
    with (out/'historical-candidates.jsonl').open('w') as f:
        stop=False
        for domain,row in [(d,r) for d,r in sorted(domains.items()) if d not in completed][:10]:
            for prefix in ('new-inventory','used-inventory','searchnew','searchused'):
                q=urllib.parse.urlencode({'url':domain+'/'+prefix+'*','output':'json','filter':'status:200','pageSize':1})
                counts['queries_attempted']+=1
                try:
                    raw=get(index+'?'+q)
                    (out/(str(row)+'-'+prefix+'.jsonl')).write_text(raw)
                    for line in raw.splitlines():
                        item=json.loads(line); u=url_clean(item.get('url'))
                        if not u or host(u)!=domain: continue
                        for kind in ('new','used','lease'):
                            if score(u,'',kind)>=7 and (row,u,kind) not in seen:
                                seen.add((row,u,kind))
                                f.write(json.dumps({'row':row,'url':u,'kind':kind,'timestamp':item.get('timestamp'),'source':index,'verification':'historical_unverified','reuse_status':'review_required'})+'\n')
                                counts[kind]+=1
                    counts['queries_successful']+=1
                except urllib.error.HTTPError as e:
                    counts['http_'+str(e.code)]+=1
                    if e.code not in (404,):
                        stop=True
                except Exception as e:
                    counts[type(e).__name__]+=1
                    stop=True
                if stop: break
                time.sleep(3)
            counts['domains_queried']+=1
            if stop: break
            completed.add(domain)
            checkpoint.write_text(json.dumps(sorted(completed)))
    checkpoint.write_text(json.dumps(sorted(completed)))
    report={'counts':dict(counts),'eligible_domains':len(domains),'production_changed':False,'pilot_limit':10}
    (out/'report.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report))
if __name__=='__main__': main()
