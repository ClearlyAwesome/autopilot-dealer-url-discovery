"""One bounded read per documented endpoint. Aggregate diagnostics only."""
import json
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def get_json(url):
    req=Request(url,headers={"Accept":"application/json","User-Agent":"AutoPilotInventoryEvaluation/0.2 (+https://autopilotbuyer.com)"})
    with build_opener(NoRedirect()).open(req,timeout=15) as r:
        if r.headers.get("cf-mitigated","").lower()=="challenge":
            raise ValueError("challenge")
        if "json" not in r.headers.get("Content-Type","").lower():
            raise ValueError("non_json")
        b=r.read(1000001)
        if len(b)>1000000:
            raise ValueError("response_limit")
        return json.loads(b)

def summarize(p):
    rows=p if isinstance(p,list) else next((p[k] for k in ("items","vehicles","results","listings","data") if isinstance(p.get(k),list)),None) if isinstance(p,dict) else None
    if rows is None:
        return {"status":"schema_review","keys":sorted(p) if isinstance(p,dict) else []}
    from re import fullmatch
    vins={str(r.get("vin","")).upper() for r in rows if isinstance(r,dict)}
    letters=dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ",[1,2,3,4,5,6,7,8,1,2,3,4,5,7,9,2,3,4,5,6,7,8,9]))
    weights=[8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2]
    def valid(v):
        if not fullmatch("[A-HJ-NPR-Z0-9]{17}",v): return False
        rem=sum((int(c) if c.isdigit() else letters[c])*w for c,w in zip(v,weights))%11
        return v[8]==("X" if rem==10 else str(rem))
    totals={}
    if isinstance(p,dict):
        for obj in (p,p.get("pagination",{})):
            if isinstance(obj,dict):
                for k in ("total","totalCount","totalPages","count","num_found"):
                    if type(obj.get(k)) is int: totals[k]=obj[k]
    return {"status":"observed","sampleRows":len(rows),"validUniqueVins":sum(valid(v) for v in vins),"reportedTotals":totals,"rowFields":sorted({k for r in rows if isinstance(r,dict) for k in r})}

def remora_schema(p):
    if not isinstance(p,dict) or not str(p.get("openapi","")).startswith("3."):
        return {"status":"schema_review"}
    operations=[]
    for path,methods in p.get("paths",{}).items():
        if not isinstance(methods,dict): continue
        for method in ("get","post"):
            op=methods.get(method)
            if isinstance(op,dict) and op.get("operationId") in ("search_inventory","searchInventory"):
                operations.append({"method":method,"path":path,"operationId":op["operationId"],"parameters":[x.get("name") for x in op.get("parameters",[]) if isinstance(x,dict)]})
    return {"status":"openapi_observed","paths":sorted(p.get("paths",{})),"inventoryOperations":operations}

def main():
    config=json.loads(Path(__file__).with_name("api-candidates.json").read_text())
    targets=[(s["id"],s["url"],summarize) for s in config["sources"] if s["status"]=="evaluation"]
    targets += [("remora:"+h,"https://"+h+config["remora"]["discoveryPath"],remora_schema) for h in config["remora"]["sampleHosts"]]
    for name,url,handler in targets:
        try: result=handler(get_json(url))
        except HTTPError as e: result={"status":"stop_http","httpStatus":e.code}
        except (URLError,TimeoutError,ValueError,TypeError) as e: result={"status":"stop_error","errorType":type(e).__name__}
        print(json.dumps({"source":name,**result,"productionDisplayEnabled":False}),flush=True)
if __name__=="__main__": main()
