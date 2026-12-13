"""Bounded targeted market evaluation with decoded image verification."""
import json,importlib.util,io,socket,ipaddress,sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
from urllib.error import HTTPError,URLError
from PIL import Image
from autosxchange_mcp import search,NoRedirect
s=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
market,zip_code,make,model=sys.argv[1:5]
limit=10
result=search(make,model,zip_code,limit)
rows={}
def walk(x):
    if isinstance(x,dict):
        if c.valid(x.get("vin")): rows.setdefault(x["vin"],x)
        for v in x.values(): walk(v)
    elif isinstance(x,list):
        for v in x: walk(v)
walk(result.get("structuredContent",{}))
for item in ([] if rows else result.get("content",[])):
    if item.get("type")=="text":
        try: walk(json.loads(item["text"]))
        except (ValueError,KeyError): pass
verified=0; usable=0; urls_count=0; errors={}; blocked=set()
for row in rows.values():
    urls=c.photo_urls(row.get("image"),row.get("images"),row.get("photos"))
    urls_count+=bool(urls)
    ok=False
    for url in sorted(urls)[:1]:
        p=urlsplit(url)
        if p.hostname in blocked or p.fragment or p.port or not p.hostname:
            errors["skipped_url"]=errors.get("skipped_url",0)+1
            continue
        if p.query:
            from urllib.parse import parse_qs
            if not set(parse_qs(p.query)).issubset({"impolicy","w","h","width","height","quality","format","resize"}):
                errors["unreviewed_query"]=errors.get("unreviewed_query",0)+1
                continue
        try:
            if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(p.hostname,443)):
                errors["nonpublic_dns"]=errors.get("nonpublic_dns",0)+1
                continue
            with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"image/*","User-Agent":"AutoPilotInventoryEvaluation/0.1"}),timeout=12) as r:
                b=r.read(8000001)
                if len(b)>8000000 or not r.headers.get("Content-Type","").startswith("image/"): raise ValueError("invalid image response")
                im=Image.open(io.BytesIO(b)); im.verify()
                ok=im.width>=200 and im.height>=150
                if not ok: errors["undersized"]=errors.get("undersized",0)+1
        except HTTPError as e:
            errors[str(e.code)]=errors.get(str(e.code),0)+1
            if e.code in (401,403,429): blocked.add(p.hostname)
        except (OSError,ValueError,TimeoutError,URLError) as e: errors[type(e).__name__]=errors.get(type(e).__name__,0)+1
    verified+=ok
    usable+=bool(ok and row.get("year") and row.get("make") and row.get("model") and isinstance(row.get("price"),(int,float)) and row["price"]>0 and row.get("seller") and row.get("listingUrl"))
print(json.dumps({"market":market,"requested":limit,"validUniqueVins":len(rows),"vehiclesWithPhotoUrls":urls_count,"vehiclesWithDecodedImages":verified,"inventoryAndDecodedImage":usable,"technicalYieldPercent":100*usable/limit,"visualVehicleMatchVerified":False,"fullAcceptancePercent":None,"imageErrors":errors,"productionDisplayEnabled":False}),flush=True)
