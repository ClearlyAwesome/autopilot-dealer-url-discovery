"""Test real preview images in a mobile-sized browser; no crawling."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch()
    page=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=2)
    responses=[]
    page.on("response",lambda r:responses.append({"url":r.url,"status":r.status,"type":r.headers.get("content-type","")}) if r.url.startswith("https://pictures.dealer.com/") else None)
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(("file:","https://pictures.dealer.com/a/autonationtoyotascionlasvegas/")) else route.abort())
    page.goto(Path("inventory-engine/gallery-preview.html").resolve().as_uri(),wait_until="domcontentloaded")
    page.evaluate("document.querySelectorAll('.slide img').forEach(i=>i.loading='eager')")
    page.wait_for_function("Array.from(document.querySelectorAll('.slide img')).every(i=>i.complete)",timeout=35000)
    photos=page.locator(".slide img").evaluate_all("(imgs)=>imgs.map(i=>({url:i.currentSrc,width:i.naturalWidth,height:i.naturalHeight}))")
    print(json.dumps({"photos":photos,"responses":responses}),flush=True)
    assert photos and all(i["width"]>0 for i in photos),"No rendered images"
    if len(photos)>1:
        page.locator("#next").click()
        page.wait_for_function("document.querySelector('#count').textContent.startsWith('2 /')")
        page.locator("#prev").click()
        page.wait_for_function("document.querySelector('#count').textContent.startsWith('1 /')")
    page.locator(".slide img").first.click()
    assert page.locator("#full").is_visible()
    page.locator("#close").click()
    assert not page.locator("#full").is_visible()
    print(json.dumps({"rendered":len(photos),"horizontalNavigationTested":len(photos)>1,"fullscreen":True,"productionDisplayEnabled":False}),flush=True)
    b.close()
