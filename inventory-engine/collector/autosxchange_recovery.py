"""Targeted exact-VIN recovery evaluation; no commercial display or bulk harvesting."""
import json,sys
from urllib.error import HTTPError,URLError
from autosxchange_mcp import search,call
from autosxchange_market_quality import rows_by_vin,returned_photo_urls,verify_image,audit

def complete(row):
    return all(row.get(k) for k in ("year","make","model","seller","listingUrl")) and type(row.get("price")) in (int,float) and row["price"]>0

def main():
    market,zip_code,make,model=sys.argv[1:5]
    original=search(make,model,zip_code,10)
    rows=rows_by_vin(original)
    blocked=set()
    cache={}
    def checked(url,unused):
        if url not in cache: cache[url]=verify_image(url,blocked)
        return cache[url]
    before=audit(original,market,verifier=checked)
    recovered=[]; attempts=0; errors={}; matched=0
    for vin,records in rows.items():
        urls=returned_photo_urls(records)
        if any(complete(r) for r in records) and any(checked(u,blocked)[0] for u in urls):continue
        if attempts>=3:break
        attempts+=1
        try:
            detail=call("tools/call",{"name":"get_listing","arguments":{"vin":vin}})
            exact=rows_by_vin(detail).get(vin,[])
            # Keep only same listing/seller; never attach a different dealer's price or pictures.
            same=[d for d in exact if any(d.get("listingUrl") and d.get("listingUrl")==r.get("listingUrl") and d.get("seller")==r.get("seller") for r in records)]
            if same:
                matched+=1
                recovered.extend(same)
        except HTTPError as e:
            errors[str(e.code)]=errors.get(str(e.code),0)+1
            if e.code in (401,403,429):break
        except (ValueError,TimeoutError,URLError,OSError) as e:
            k=type(e).__name__;errors[k]=errors.get(k,0)+1
            break
    combined={"structuredContent":[r for group in rows.values() for r in group]+recovered}
    after=audit(combined,market,verifier=checked)
    print(json.dumps({"market":market,"detailRequests":attempts,"sameListingMatches":matched,"errors":errors,"before":before,"after":after,"productionDisplayEnabled":False}),flush=True)
if __name__=="__main__":main()
