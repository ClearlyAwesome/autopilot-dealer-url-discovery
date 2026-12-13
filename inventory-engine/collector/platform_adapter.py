"""Offline structured inventory adapter for permitted HTML snapshots.
No remote requests, script execution, or proprietary endpoints.
"""
import re
from urllib.parse import urljoin,urlsplit
from platform_fingerprint import fingerprint
from collect import metadata
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
catalog=importlib.util.module_from_spec(spec);spec.loader.exec_module(catalog)
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
def scalar(x):
    return x.get("name",x.get("value")) if isinstance(x,dict) else x
def extract(html,url,platform):
    if fingerprint(html)["platformHint"]!=platform: raise ValueError("platform not established")
    rows={}
    for node in walk(metadata(html,url)):
        vin=node.get("vehicleIdentificationNumber",node.get("vin"))
        if not catalog.valid(vin): continue
        offer=node.get("offers") or {}
        if isinstance(offer,list): offer=next((x for x in offer if isinstance(x,dict)),{})
        if not isinstance(offer,dict): offer={}
        images=catalog.photo_urls(node.get("image"),node.get("images"),node.get("photos"))
        condition=str(node.get("itemCondition",offer.get("itemCondition",""))).lower()
        row={"vin":vin,"make":scalar(node.get("brand")),"model":scalar(node.get("model")),"trim":scalar(node.get("vehicleConfiguration")),"year":scalar(node.get("vehicleModelDate",node.get("modelDate"))),"mileage":scalar(node.get("mileageFromOdometer")),"price":offer.get("price"),"currency":offer.get("priceCurrency"),"condition":"new" if condition.endswith("newcondition") else "used" if condition.endswith("usedcondition") else "unknown","images":sorted(images)}
        old=rows.get(vin)
        if old: old["images"]=sorted(set(old["images"])|images)
        else: rows[vin]=row
    return list(rows.values())
if __name__=="__main__":
    import sys,json
    platform=sys.argv[1]
    domains={"dealercom":"dealer.com","dealeron":"dealeron.com","dealerinspire":"dealerinspire.com"}
    fixture={"@context":"https://schema.org","@type":"Car","vehicleIdentificationNumber":"1M8GDM9AXKP042788","brand":{"name":"Test"},"model":"Fixture","image":["https://example.invalid/vehicle.jpg"],"offers":{"price":"20000","priceCurrency":"USD","itemCondition":"https://schema.org/UsedCondition"}}
    html='<script src="https://cdn.'+domains[platform]+'/a.js"></script><script type="application/ld+json">'+json.dumps(fixture)+'</script>'
    rows=extract(html,"https://example.invalid/inventory",platform)
    assert len(rows)==1 and rows[0]["condition"]=="used" and rows[0]["images"]
    assert not extract(html.replace("1M8GDM9AXKP042788","INVALID"),"https://example.invalid/inventory",platform)
    print("PASS",platform,"synthetic structured inventory adapter")
