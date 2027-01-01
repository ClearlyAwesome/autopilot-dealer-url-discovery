"""Discover public directory candidates; no dealer catalog collection."""
import importlib.util,json,re,time
from pathlib import Path
from urllib.error import HTTPError
base=Path(__file__).parent
spec=importlib.util.spec_from_file_location("catalog",base/"catalog-evaluation.py")
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
known={x["host"] for x in json.loads((base/"remora-expansion-queue.json").read_text())}
known.update(["forestlake.furymotors.com","abhonda.com","perkinsmotors.com"])
seen=set();fresh=[];offset=0
while True:
    url=f"https://webmcp.com/api/v1/sites?platform=remora&fields=minimal&limit=100&offset={offset}"
    data=c.read(url)
    rows=data if isinstance(data,list) else next((data[k] for k in ("sites","results","items","data") if isinstance(data.get(k),list)),None)
    if rows is None: raise ValueError("directory schema review required")
    if not rows: break
    batch=set()
    for row in rows:
        host=row.get("host","").lower()
        if not re.fullmatch(r"[a-z0-9]+(?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}",host): continue
        batch.add(host)
        if host not in known and host not in seen: fresh.append(host)
    if not batch-seen: raise ValueError("directory pagination repeated")
    seen.update(batch)
    if len(rows)<100: break
    offset+=len(rows);time.sleep(3)
print(json.dumps({"directoryHosts":len(seen),"newCandidates":len(fresh),"hosts":sorted(fresh),"permission":"unverified; discovery only"}))
