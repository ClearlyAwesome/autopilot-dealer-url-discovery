import csv, hashlib, json, datetime, urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

STATES = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
SOURCES = {
 "CT": ("https://data.ct.gov/api/v3/views/apne-w8c6/export.csv?accessType=DOWNLOAD", "https://data.ct.gov/d/apne-w8c6"),
 "NY": ("https://data.ny.gov/api/v3/views/nhjr-rpi2/export.csv?accessType=DOWNLOAD", "https://data.ny.gov/d/nhjr-rpi2"),
}
PAGES = {
 "TX":"https://texasdmv.my.salesforce-sites.com/dealers/motorvehicledealerliststaging",
 "AZ":"https://azdot.gov/dealer-licensing-old",
 "WI":"https://wisconsindot.gov/Pages/dmv/dlr-agents/tips-tls-dlr/buyerslicissued.aspx",
 "VA":"https://mvdb.virginia.gov/search-active-dealers/",
 "WA":"https://catalog.data.gov/?keyword=dealer",
}
OUT=Path("dmv-staging")
def acquire(item):
    state,(url,landing)=item
    result=dict(state=state,source=url,landing=landing,reuse_status="review_required")
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"AutoPilot public government dataset acquisition"})
        with urllib.request.urlopen(req,timeout=120) as response:
            data=response.read(100_000_001)
        if len(data)>100_000_000 or not data or data.lstrip().startswith(b"<"):
            raise ValueError("Unexpected response")
        import io
        reader=csv.reader(io.StringIO(data.decode("utf-8-sig")))
        headers=next(reader)
        if len(headers)<2: raise ValueError("Not a multi-column CSV")
        count=sum(1 for r in reader if any(r))
        if not count: raise ValueError("Empty dataset")
        (OUT/(state+".csv")).write_bytes(data)
        result.update(status="downloaded_unfiltered",rows=count,headers=headers,sha256=hashlib.sha256(data).hexdigest())
    except Exception as exc:
        result.update(status="download_failed",error=str(exc))
    return result
def main():
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(acquire,SOURCES.items()))
    found={r["state"]:r for r in results}
    registry=[found.get(s,dict(state=s,status="source_identified_download_pending" if s in PAGES else "research_pending",landing=PAGES.get(s,""))) for s in STATES]
    report=dict(checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),jurisdictions=registry,production_queue_changed=False)
    (OUT/"progress.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if any(r["status"]=="download_failed" for r in results): raise SystemExit(1)
if __name__=="__main__": main()
