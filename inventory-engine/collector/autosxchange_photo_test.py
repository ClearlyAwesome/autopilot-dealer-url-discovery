"""One targeted search and at most two public image reachability checks."""
import json,importlib.util
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
from urllib.error import HTTPError,URLError
from autosxchange_mcp import search,NoRedirect
s=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
result=search("Toyota","RAV4","89146")
rows={}
def walk(x):
    if isinstance(x,dict):
        if c.valid(x.get("vin")): rows.setdefault(x["vin"],x)
        for v in x.values(): walk(v)
    elif isinstance(x,list):
        for v in x: walk(v)
walk(result.get("structuredContent",{}))
for item in result.get("content",[]):
    if item.get("type")=="text":
        try: walk(json.loads(item["text"]))
        except (ValueError,KeyError): pass
print(json.dumps({"summary":c.summary(list(rows.values()))}),flush=True)
tested=0
for vin,row in rows.items():
    for url in sorted(c.photo_urls(row.get("image"),row.get("photos"),row.get("images"))):
        if tested>=2: break
        p=urlsplit(url)
        if p.query or p.fragment or p.port or not p.hostname or "." not in p.hostname: continue
        # Only public DNS targets; never follow redirects or use credentials.
        import socket,ipaddress
        try:
            if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(p.hostname,443)): continue
        except OSError: continue
        tested+=1
        out={"vin":vin,"title":row.get("title"),"imageUrl":url,"listingUrl":row.get("listingUrl"),"verified":False}
        try:
            with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"image/*","Range":"bytes=0-65535","User-Agent":"AutoPilotInventoryEvaluation/0.1"}),timeout=15) as r:
                b=r.read(65536); mime=r.headers.get("Content-Type","")
                magic=b.startswith((b"\xff\xd8\xff",b"\x89PNG\r\n\x1a\n",b"GIF87a",b"GIF89a")) or (b[:4]==b"RIFF" and b[8:12]==b"WEBP")
                out.update(httpStatus=r.status,contentType=mime,verified=bool(magic and mime.startswith("image/")))
        except HTTPError as e: out["httpStatus"]=e.code
        except (URLError,TimeoutError,ValueError) as e: out["errorType"]=type(e).__name__
        print(json.dumps({"photoTest":out}),flush=True)
        if out.get("httpStatus") in (401,403,429): break
    if tested>=2: break
print(json.dumps({"tested":tested,"productionDisplayEnabled":False}),flush=True)
