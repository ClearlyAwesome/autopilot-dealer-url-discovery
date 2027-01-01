"""Offline DOM extraction informed by MIT Ford Scrape and Bimmer Scrape.
References: agelter/ford-scrape and ucabvas/bimmer-scrape.
Independent implementation; no remote requests or script execution.
"""
from scrapy import Selector
from urllib.parse import urljoin
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
catalog=importlib.util.module_from_spec(spec);spec.loader.exec_module(catalog)
SELECTORS={
 "dealercom":"ul.gv-inventory-list > li[data-vin]",
 "dealeron":".srpVehicle.hasVehicleInfo[data-vin]",
 "dealerinspire":".vehicle.list-view"
}
def extract_dom(html,url,platform):
    rows={}
    for card in Selector(text=html).css(SELECTORS[platform]):
        a=card.attrib
        vin=(a.get("data-vin") or card.css(".vinstock span:first-child::text").get() or "").strip().upper()
        if not catalog.valid(vin): continue
        images=catalog.photo_urls([urljoin(url,x) for x in card.css("img::attr(src), img::attr(data-src)").getall() if x and not x.startswith("data:")])
        row={"vin":vin,"year":a.get("data-year"),"make":a.get("data-make"),"model":a.get("data-model"),"trim":a.get("data-trim"),"price":a.get("data-price"),"msrp":a.get("data-msrp"),"mileage":a.get("data-mileage") or a.get("data-odometer"),"images":sorted(images),"condition":"unknown"}
        if vin in rows: rows[vin]["images"]=sorted(set(rows[vin]["images"])|images)
        else: rows[vin]=row
    return list(rows.values())
if __name__=="__main__":
    import sys
    p=sys.argv[1]
    tag,cls={"dealercom":("li",""),"dealeron":("div","srpVehicle hasVehicleInfo"),"dealerinspire":("div","vehicle list-view")}[p]
    html=f'<ul class="gv-inventory-list"><{tag} class="{cls}" data-vin="1M8GDM9AXKP042788" data-make="Test"><img src="/vehicle.jpg"></{tag}></ul>'
    assert len(extract_dom(html,"https://example.invalid",p))==1
    assert extract_dom(html,"https://example.invalid",p)[0]["images"]==["https://example.invalid/vehicle.jpg"]
    assert not extract_dom(html.replace("1M8GDM9AXKP042788","INVALID"),"https://example.invalid",p)
    print("PASS",p,"upstream-informed DOM fixture")
