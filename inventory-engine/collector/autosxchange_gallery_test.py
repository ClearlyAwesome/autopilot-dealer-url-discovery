"""Read-only exact VIN detail evaluation; no scraping or guessed photo paths."""
import json, importlib.util
from pathlib import Path
from autosxchange_mcp import call
s=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
vin="2T3P1RFVXPW362703"
r=call("tools/call",{"name":"get_listing","arguments":{"vin":vin}})
rows=[]
def walk(x):
    if isinstance(x,dict):
        if x.get("vin")==vin: rows.append(x)
        for v in x.values(): walk(v)
    elif isinstance(x,list):
        for v in x: walk(v)
walk(r.get("structuredContent",{}))
for item in r.get("content",[]):
    if item.get("type")=="text":
        try: walk(json.loads(item["text"]))
        except (ValueError,KeyError): pass
urls=set()
for row in rows: urls.update(c.photo_urls(*(row.get(k) for k in ("image","images","photos","gallery","media"))))
print(json.dumps({"vin":vin,"matchedRecords":len(rows),"fields":sorted({k for row in rows for k in row}),"photoCount":len(urls),"imageUrls":sorted(u for u in urls if "?" not in u and "#" not in u)[:4],"productionDisplayEnabled":False}),flush=True)
