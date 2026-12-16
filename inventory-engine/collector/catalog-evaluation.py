"""Bounded documented catalog evaluation; aggregate output only."""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone
import re
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def read(url):
    with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"application/json","User-Agent":"AutoPilotInventoryEvaluation/0.3 (+https://autopilotbuyer.com)"}),timeout=30) as r:
        if r.headers.get("cf-mitigated","").lower()=="challenge" or "json" not in r.headers.get("Content-Type","").lower(): raise ValueError("unexpected_response")
        b=r.read(20000001)
        if len(b)>20000000: raise ValueError("response_limit")
        return json.loads(b)
def valid(v):
    if not isinstance(v,str) or not re.fullmatch("[A-HJ-NPR-Z0-9]{17}",v): return False
    letters=dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ",[1,2,3,4,5,6,7,8,1,2,3,4,5,7,9,2,3,4,5,6,7,8,9]))
    rem=sum((int(c) if c.isdigit() else letters[c])*w for c,w in zip(v,[8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2]))%11
    return v[8]==("X" if rem==10 else str(rem))
def photo_urls(*inputs):
    from urllib.parse import urlsplit
    out=set()
    def walk(v,depth=0):
        if depth>5 or len(out)>=50: return
        if isinstance(v,list):
            for x in v: walk(x,depth+1)
        elif isinstance(v,dict):
            for k in ("url","src","contentUrl","imageUrl","image_url","full","large","original","primaryImageUrl","images","photos","gallery"):
                if k in v: walk(v[k],depth+1)
        elif isinstance(v,str):
            try:
                u=urlsplit(v)
                if u.scheme=="https" and u.hostname and not u.username and not u.password and not re.search(r"placeholder|no[-_]?image|coming[-_]?soon|stock[-_]?photo",u.path,re.I):
                    out.add(v)
            except ValueError: pass
    for x in inputs: walk(x)
    return out

def summary(p):
    rows=p if isinstance(p,list) else next((p[k] for k in ("items","vehicles","results","listings","data") if isinstance(p.get(k),list)),None) if isinstance(p,dict) else None
    if rows is None: return {"status":"schema_review","keys":sorted(p) if isinstance(p,dict) else []}
    rows=[r for r in rows if isinstance(r,dict)]
    if len(rows)>10000: raise ValueError("row_limit")
    counts={}
    photos_by_vin={}
    image_shapes={}
    for r in rows:
        vin=r.get("vin")
        media=r.get("media") if isinstance(r.get("media"),dict) else {}
        urls=photo_urls(r.get("image"),r.get("photos"),r.get("images"),media.get("primaryImageUrl"),media.get("images"),media.get("photos"),media.get("gallery"))
        if valid(vin): photos_by_vin.setdefault(vin,set()).update(urls)
        for key in ("image","photos","images","media"):
            value=r.get(key)
            if value is not None:
                shape=key+":"+type(value).__name__
                if isinstance(value,list) and value:
                    shape+=":"+type(value[0]).__name__
                    if isinstance(value[0],dict): shape+=":"+",".join(sorted(value[0]))
                if isinstance(value,dict): shape+=":"+",".join(sorted(value))
                image_shapes[shape]=image_shapes.get(shape,0)+1
        condition=r.get("new_used",r.get("condition_type",r.get("condition")))
        if r.get("isNew") is True: condition="new"
        elif r.get("isNew") is False: condition="used"
        c=str(condition).lower()
        if c not in ("new","used","cpo","n","u"): c="unknown"
        counts[c]=counts.get(c,0)+1
    totals={}
    if isinstance(p,dict):
        for obj in (p,p.get("pagination"),p.get("meta")):
            if isinstance(obj,dict):
                for k in ("total","totalCount","totalPages","total_pages","count","page","per_page","pageSize"):
                    if type(obj.get(k)) is int: totals[k]=obj[k]
    return {"status":"observed","rows":len(rows),"vinsWithPhotoUrls":sum(bool(x) for x in photos_by_vin.values()),"vinsWithMultiplePhotoUrls":sum(len(x)>1 for x in photos_by_vin.values()),"photoUrlAssociations":sum(len(x) for x in photos_by_vin.values()),"photoFieldShapes":image_shapes,"imageReachabilityVerified":False,"validUniqueVins":len({r["vin"] for r in rows if valid(r.get("vin"))}),"conditionCounts":counts,"dealerIds":len({str(r["dealer_id"]) for r in rows if r.get("dealer_id") is not None}),"reportedTotals":totals,"rowFields":sorted({k for r in rows for k in r if k not in ("appraiser_name","description")}),"lastSync":p.get("syncInfo",{}).get("lastSuccessfulSyncAt") if isinstance(p,dict) and isinstance(p.get("syncInfo"),dict) else None}
def main():
    targets={"ole-ben":"https://olebenfranklinmotors.com/api/public/v1/inventory/all","reed-graff":"https://rgapi-fyo5.onrender.com/inventory","irvine":"https://irvineautohub.com/api/v1/inventory?page=1&pageSize=48","remora-forestlake":"https://forestlake.furymotors.com/mcp-search?page=1&per_page=5"}
    for name,url in targets.items():
        try: result=summary(read(url))
        except HTTPError as e: result={"status":"stop_http","httpStatus":e.code}
        except (URLError,TimeoutError,ValueError,TypeError) as e: result={"status":"stop_error","errorType":type(e).__name__}
        print(json.dumps({"source":name,**result,"productionDisplayEnabled":False}),flush=True)
if __name__=="__main__": main()
