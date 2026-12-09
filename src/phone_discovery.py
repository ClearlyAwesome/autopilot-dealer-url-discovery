#!/usr/bin/env python3
"""Append-only dealership business phone acquisition from approved source rows and public sites."""
import argparse,csv,datetime as dt,glob,json,re
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from bs4 import BeautifulSoup
from discover import fetch,url_clean,same_site,identity_ok,public_contacts,FetchError,RobotsBlocked,now_utc

FIELDS=["Sheet Row","Source ID","Dealership","Website","Main Phone","Sales Phone","Phone Source URL","Source Type","Verification","Checked At UTC","Source Release"]
AUDIT=["Sheet Row","Source ID","Website","Checked At UTC","Status","Notes"]
SOURCE_URL="https://docs.overturemaps.org/"

def read(path):
    if not Path(path).exists(): return []
    with open(path,encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))

def append(path,headers,records):
    if not records: return
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    exists=p.exists() and p.stat().st_size>0
    if exists:
        with p.open(encoding="utf-8-sig",newline="") as f:
            if next(csv.reader(f),[])!=headers: raise RuntimeError("Unexpected existing phone file format")
    with p.open("a" if exists else "w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=headers)
        if not exists: w.writeheader()
        w.writerows(records)

def phone(value):
    s=(value or "").strip()
    if s.lower().startswith("tel:"): s=s[4:]
    s=s.split(";")[0].split("?")[0]
    s=re.sub(r"(?:ext(?:ension)?\.?|x)\s*[:.]?\s*\d+\s*$","",s,flags=re.I)
    d=re.sub(r"\D","",s)
    if len(d)==11 and d.startswith("1"): d=d[1:]
    if len(d)!=10 or d[0] in "01" or d[3] in "01": return ""
    if d[3:6]=="555" and 100<=int(d[6:])<=199: return ""
    return "+1"+d

def rights(row):
    source=row.get("Source ID","")
    provenance=(row.get("Source Provenance") or "").lower()
    if source.startswith("overture:") and not provenance: return False
    if provenance and ("foursquare" in provenance or not any(p in provenance for p in ("cdla-permissive-2.0","cc0-1.0"))): return False
    return True

def extract(html):
    soup=BeautifulSoup(html[:450000],"html.parser")
    candidates=[]
    for a in soup.select('a[href^="tel:"]'):
        number=phone(a.get("href",""))
        if number:
            context=a.get_text(" ",strip=True).lower()
            if not re.search(r"\b(sales|service|parts|fax)\b",context) and a.parent and len(a.parent.select('a[href^="tel:"]'))==1:
                context+=" "+a.parent.get_text(" ",strip=True)[:65].lower()
            candidates.append((number,context))
    for script in soup.find_all("script",type="application/ld+json"):
        try: root=json.loads(script.string or script.get_text())
        except (TypeError,ValueError): continue
        def traverse(value,level=0):
            if level>4: return
            if isinstance(value,list):
                for v in value[:20]: traverse(v,level+1)
            if isinstance(value,dict):
                kinds=value.get("@type",[])
                if isinstance(kinds,str): kinds=[kinds]
                if any(isinstance(k,str) and k.lower() in ("autodealer","automotivebusiness","localbusiness","organization") for k in kinds):
                    n=phone(value.get("telephone",""))
                    if n:candidates.append((n,"structured business telephone"))
                for key in ("@graph","mainEntity"):
                    if key in value: traverse(value[key],level+1)
        traverse(root)
    sales=next((n for n,c in candidates if "sales" in c and not re.search(r"\b(fax|service|parts)\b",c)),"")
    general=next((n for n,c in candidates if not re.search(r"\b(fax|service|parts)\b",c)),"")
    return general or sales,sales

def check(item):
    rid,row=item
    start=url_clean(row.get("Website",""))
    if not start:return rid,row,"missing_website","","","",""
    try:
        html,actual=fetch(start)
        if not same_site(start,actual) and not identity_ok(row,html):
            return rid,row,"redirect_mismatch","","",actual,""
        main,sales=extract(html)
        evidence=actual
        if not main:
            _,_,pages=public_contacts(html,actual)
            for page in pages[:1]:
                try:
                    page_html,final=fetch(page)
                    if same_site(actual,final):
                        main,sales=extract(page_html)
                        if main:evidence=final
                except FetchError: pass
        return rid,row,"published_unverified" if main else "not_found",main,sales,evidence,""
    except RobotsBlocked:
        return rid,row,"robots_blocked","","",start,""
    except FetchError as exc:
        return rid,row,"fetch_unavailable","","",start,str(exc)[:120]
    except Exception as exc:
        return rid,row,"error","","",start,type(exc).__name__+": "+str(exc)[:120]

def record(rid,row,number,sales,evidence,kind,status,stamp):
    return dict(zip(FIELDS,[rid,row.get("Source ID",""),row.get("Dealership",""),row.get("Website",""),
        number,sales,evidence,kind,status,stamp,row.get("Source Release","")]))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--web-batch",type=int,default=120)
    p.add_argument("--workers",type=int,default=12)
    a=p.parse_args()
    if not 0<=a.web_batch<=1000 or not 1<=a.workers<=20:p.error("Invalid worker limits")
    directory={}
    for path in sorted(glob.glob("data/dealers-*.csv")):
        for r in read(path):
            rid=(r.get("Sheet Row") or "").strip()
            if not rid.isdigit() or rid in directory:raise RuntimeError("Duplicate or invalid dealership identifier")
            directory[rid]=r
    if not directory:raise RuntimeError("Directory empty")
    previous=read("results/phones.csv")
    existing={r["Sheet Row"] for r in previous}
    if len(existing)!=len(previous) or not existing.issubset(directory):raise RuntimeError("Existing phone identity integrity failure")
    recent={}
    for row in read("results/phone_audit.csv"):
        try:
            timestamp=dt.datetime.fromisoformat(row["Checked At UTC"].replace("Z","+00:00"))
            rid=row["Sheet Row"]
            recent[rid]=max(timestamp,recent.get(rid,dt.datetime.min.replace(tzinfo=dt.timezone.utc)))
        except (ValueError,KeyError):raise RuntimeError("Malformed prior phone audit")
    stamp=now_utc().isoformat(timespec="seconds")
    added=[]; audits=[];stats=Counter()
    items=sorted(directory.items(),key=lambda x:int(x[0]))
    for rid,row in items:
        if rid in existing:continue
        n=phone(row.get("Phone",""))
        if n and rights(row):
            added.append(record(rid,row,n,"",SOURCE_URL if row.get("Source Provenance") else row.get("Website",""),
                                "approved_directory" if row.get("Source Provenance") else "source_directory",
                                "source_unverified",stamp))
            existing.add(rid);stats["source_added"]+=1
    cutoff=now_utc()-dt.timedelta(days=30)
    pending=[item for item in items if item[0] not in existing and (item[0] not in recent or recent[item[0]]<cutoff)]
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures=[pool.submit(check,item) for item in pending[:a.web_batch]]
        for future in as_completed(futures):
            rid,row,status,main,sales,evidence,note=future.result()
            audits.append(dict(zip(AUDIT,[rid,row.get("Source ID",""),row.get("Website",""),stamp,status,note])))
            stats[status]+=1
            if main and rid not in existing:
                added.append(record(rid,row,main,sales,evidence,"official_website",status,stamp))
                existing.add(rid)
    append("results/phones.csv",FIELDS,sorted(added,key=lambda x:int(x["Sheet Row"])))
    append("results/phone_audit.csv",AUDIT,sorted(audits,key=lambda x:int(x["Sheet Row"])))
    report={"directory_count":len(directory),"with_phone":len(existing),"missing_phone":len(directory)-len(existing),
        "added_this_run":len(added),"web_attempted_this_run":len(audits),"status_counts":dict(stats),
        "next_web_candidates":max(0,len(pending)-len(audits)),"checked_at_utc":stamp,
        "note":"Licensed directory and published website phone numbers are not dialability verified."}
    if added or audits:
        Path("results/phone_progress.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
