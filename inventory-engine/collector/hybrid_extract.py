"""Combine structured and platform DOM extraction on authorized snapshots.
No network access. Browser rendering remains an explicit offline fixture path.
"""
from platform_fingerprint import fingerprint
from upstream_dom import extract_dom, SELECTORS
from platform_adapter import extract, catalog
from scrapy import Selector
def hybrid_extract(html,url):
    hint=fingerprint(html)["platformHint"]
    if hint not in SELECTORS:
        return {"platform":hint,"method":"structured_existing_ingest","rows":[]}
    rows={}
    for row in extract(html,url,hint)+extract_dom(html,url,hint):
        vin=row["vin"]
        if vin not in rows: rows[vin]=row.copy(); continue
        old=rows[vin]
        old["images"]=sorted(set(old.get("images",[]))|set(row.get("images",[])))
        for k,v in row.items():
            if k!="images" and old.get(k) in (None,"","unknown") and v not in (None,"","unknown"): old[k]=v
    return {"platform":hint,"method":"structured_plus_dom","rows":list(rows.values())}
def route_snapshot(snapshot,url):
    if snapshot.get("status")!=200 or snapshot.get("challenge"):
        return {"method":"stop","rows":[]}
    if snapshot.get("format")=="html":
        html=snapshot.get("body","")
        title=(Selector(text=html).css("title::text").get() or "").lower()
        if any(x in title for x in ("access denied","just a moment","verify you are human","captcha","request blocked","attention required")):
            return {"method":"stop","rows":[]}
        return hybrid_extract(html,url)
    if snapshot.get("format")=="feed":
        return {"method":"existing_authorized_feed_ingest","rows":[]}
    return {"method":"unsupported","rows":[]}
if __name__=="__main__":
    import json
    vin="1M8GDM9AXKP042788"
    fixture={"@context":"https://schema.org","@type":"Car","vehicleIdentificationNumber":vin,"model":"Fixture","image":"https://example.invalid/a.jpg"}
    html='<script src="https://cdn.dealeron.com/a.js"></script><script type="application/ld+json">'+json.dumps(fixture)+'</script><div class="srpVehicle hasVehicleInfo" data-vin="'+vin+'" data-price="10000"><img src="/b.jpg"></div>'
    s={"format":"html","status":200,"body":html}
    result=route_snapshot(s,"https://example.invalid")
    assert len(result["rows"])==1 and len(result["rows"][0]["images"])==2
    assert result["rows"][0]["price"]=="10000"
    for status in (301,403,429,503): assert route_snapshot({**s,"status":status},"https://example.invalid")["method"]=="stop"
    assert route_snapshot({**s,"challenge":True},"https://example.invalid")["method"]=="stop"
    assert route_snapshot({**s,"body":"<title>Access denied</title>"+html},"https://example.invalid")["method"]=="stop"
    print("PASS hybrid routing and merge fixture")
