"""One-shot evaluation of a dealership's documented public read API.
No retries, redirects, credentials, photos, listing persistence or publication.
Only aggregate diagnostics are emitted; commercial display rights are not established.
"""
import json
import re
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError, URLError

URL = "https://olebenfranklinmotors.com/api/public/v1/inventory/all"
DOCS = "https://olebenfranklinmotors.com/developers"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def report(payload):
    rows = payload if isinstance(payload, list) else payload.get("vehicles") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return {"status":"unrecognized_schema","topLevelKeys":sorted(payload) if isinstance(payload,dict) else []}
    if len(rows)>1000:
        return {"status":"unexpected_size"}
    vin_shape=re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
    letters=dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ",[1,2,3,4,5,6,7,8,1,2,3,4,5,7,9,2,3,4,5,6,7,8,9]))
    weights=[8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2]
    def valid(vin):
        if not isinstance(vin,str) or not vin_shape.fullmatch(vin): return False
        rem=sum((int(c) if c.isdigit() else letters[c])*w for c,w in zip(vin,weights))%11
        return vin[8]==("X" if rem==10 else str(rem))
    vins=set(); priced=0; mileage=0; fields=set()
    for row in rows:
        if not isinstance(row,dict): continue
        fields.update(row.keys())
        v=row.get("vin")
        if isinstance(v,str) and valid(v.upper()): vins.add(v.upper())
        if isinstance(row.get("price"),(int,float)) and not isinstance(row.get("price"),bool): priced+=1
        if isinstance(row.get("mileage"),(int,float)) and not isinstance(row.get("mileage"),bool): mileage+=1
    return {"status":"observed" if vins else "no_verified_vins","rows":len(rows),"uniqueChecksumValidVins":len(vins),"numericPriceRows":priced,"numericMileageRows":mileage,"fieldNames":sorted(fields),"productionDisplayEnabled":False}

def main():
    try:
        req=Request(URL,headers={"Accept":"application/json","User-Agent":"AutoPilotInventoryEvaluation/0.1 (+https://autopilotbuyer.com)"},method="GET")
        with build_opener(NoRedirect()).open(req,timeout=20) as resp:
            if resp.headers.get("cf-mitigated","").lower()=="challenge":
                print(json.dumps({"status":"blocked_stop"})); return
            if "json" not in resp.headers.get("Content-Type","").lower():
                print(json.dumps({"status":"unexpected_content_stop","httpStatus":resp.status})); return
            data=resp.read(1_000_001)
            if len(data)>1_000_000: print(json.dumps({"status":"size_limit_stop"})); return
            print(json.dumps({"sourceDocs":DOCS,**report(json.loads(data))}))
    except HTTPError as e:
        print(json.dumps({"status":"blocked_stop" if e.code in (401,403,429,451) else "http_error_stop","httpStatus":e.code}))
    except (URLError,TimeoutError,ValueError,UnicodeError) as e:
        print(json.dumps({"status":"request_or_parse_failed","errorType":type(e).__name__}))

if __name__=="__main__":
    main()
