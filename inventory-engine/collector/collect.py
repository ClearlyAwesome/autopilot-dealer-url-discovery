"""Bounded approved-source pilot. No paid services, proxies or browser fallback."""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import scrapy
from scrapy.crawler import CrawlerProcess
import extruct

UA = "AutoPilotInventory/0.1 (+https://autopilotbuyer.com)"
STATES = frozenset("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())

def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def approved_sources(registry):
    result = []
    for s in registry:
        if s.get("status") != "approved":
            continue
        if not all(s.get(k) for k in ("sourceId", "dealerId", "evidenceRef", "approvedBy", "expiresAt")):
            raise ValueError("Missing approval details")
        if s.get("kind") != "permitted_page" or s.get("automatedCollection") is not True or s.get("consumerDisplay") is not True:
            continue
        expiry = datetime.fromisoformat(s["expiresAt"].replace("Z", "+00:00"))
        if expiry <= datetime.now(timezone.utc):
            continue
        if s.get("state") not in STATES:
            raise ValueError("Verified dealer state required")
        urls = s.get("urls")
        if not isinstance(urls, list) or not urls:
            raise ValueError("Exact approved URLs required")
        for u in urls:
            p = urlsplit(u)
            if p.scheme != "https" or not p.hostname or not re.fullmatch(r"[a-zA-Z0-9.-]+", p.netloc) or "." not in p.hostname or p.fragment:
                raise ValueError("HTTPS public hostname required")
        if len({urlsplit(u).netloc for u in urls}) != 1:
            raise ValueError("One origin per source")
        result.append(s)
    if len({s["sourceId"] for s in result}) != len(result):
        raise ValueError("Duplicate source IDs")
    if len({urlsplit(s["urls"][0]).netloc for s in result}) != len(result):
        raise ValueError("One source per origin during pilot")
    if sum(len(s["urls"]) for s in result) > 100:
        raise ValueError("Pilot limited to 100 explicitly approved URLs")
    return result

def challenge(response):
    title = (response.css("title::text").get() or "").strip().lower()
    return bool(response.headers.get(b"cf-mitigated") == b"challenge" or re.search(r"access denied|just a moment|verify you are human|request blocked|attention required|captcha", title))

def metadata(html, url):
    # Offline extraction; no external JSON-LD context retrieval.
    return extruct.extract(html, base_url=url, syntaxes=["json-ld", "microdata"], uniform=True)

class InventorySpider(scrapy.Spider):
    name = "approved_inventory"
    custom_settings = {
        "USER_AGENT": UA, "ROBOTSTXT_OBEY": True, "ROBOTSTXT_USER_AGENT": UA,
        "CONCURRENT_REQUESTS": 8, "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DOWNLOAD_DELAY": 2, "AUTOTHROTTLE_ENABLED": True,
        "REDIRECT_ENABLED": False, "METAREFRESH_ENABLED": False,
        "RETRY_ENABLED": False, "HTTPPROXY_ENABLED": False, "COOKIES_ENABLED": False,
        "DOWNLOAD_TIMEOUT": 25, "DOWNLOAD_MAXSIZE": 5000000,
        "TELNETCONSOLE_ENABLED": False, "CLOSESPIDER_TIMEOUT": 600,
        "LOG_LEVEL": "WARNING",
    }
    def __init__(self, registry, sink, **kwargs):
        super().__init__(**kwargs)
        self.sources = approved_sources(registry)
        self.sink = sink
    async def start(self):
        for source in self.sources:
            p = urlsplit(source["urls"][0])
            yield scrapy.Request(f"https://{p.netloc}/robots.txt", callback=self.robots_checked,
                errback=self.failed, cb_kwargs={"source": source}, meta={"handle_httpstatus_all": True, "dont_obey_robotstxt": True})
    def record(self, source, url, status, body="", blocked=False, reason=None):
        structured = None
        hybrid = None
        if body and status == 200 and not blocked:
            try:
                structured = metadata(body, url)
                from hybrid_extract import hybrid_extract
                hybrid = hybrid_extract(body, url)
            except Exception:
                reason = "structured_metadata_error"
        self.sink.append({"request":{"sourceId":source["sourceId"],"url":url,"observedAt":now()},
            "snapshot":{"format":"html","status":status,"body":body,"challenge":blocked,"structured":structured,"hybrid":hybrid},
            "state":source["state"],"collectorReason":reason})
    def robots_checked(self, response, source):
        # Explicitly fail closed if the robots policy cannot be read.
        if response.status != 200 or not hasattr(response,"text") or challenge(response) or "<html" in response.text[:512].lower():
            for u in source["urls"]:
                self.record(source,u,403,reason="robots_unverified")
            return
        rp = RobotFileParser()
        rp.parse(response.text.splitlines())
        allowed = []
        for u in source["urls"]:
            if rp.can_fetch(UA,u):
                allowed.append(u)
            else:
                self.record(source,u,403,reason="robots_disallowed")
        if allowed:
            yield self.page_request(source,allowed)
    def page_request(self, source, remaining):
        return scrapy.Request(remaining[0],callback=self.page,errback=self.failed,
            cb_kwargs={"source":source,"remaining":remaining},
            meta={"handle_httpstatus_all":True})
    def page(self,response,source,remaining):
        blocked = response.status in (401,403,451) or (hasattr(response,"css") and challenge(response))
        html = response.text if response.status==200 and not blocked and hasattr(response,"text") else ""
        self.record(source,remaining[0],response.status,html,blocked)
        if blocked or response.status==429 or response.status!=200:
            for u in remaining[1:]:
                self.record(source,u,429 if response.status==429 else 403 if blocked else 503,blocked=blocked,reason="origin_stopped")
        elif remaining[1:]:
            yield self.page_request(source,remaining[1:])
    def failed(self,failure):
        kw=failure.request.cb_kwargs
        source=kw["source"]
        for u in kw.get("remaining",source["urls"]):
            self.record(source,u,503,reason="network_or_policy_failure")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("registry")
    p.add_argument("output")
    p.add_argument("--execute-approved",action="store_true")
    a=p.parse_args()
    registry=json.loads(Path(a.registry).read_text())["sources"]
    eligible=approved_sources(registry)
    if not a.execute_approved or not eligible:
        print(json.dumps({"approvedSources":len(eligible),"networkRequests":0,"status":"no_live_collection"}))
        return
    sink=[]
    process=CrawlerProcess()
    process.crawl(InventorySpider,registry=registry,sink=sink)
    process.start()
    # Never write credentials or private snapshots to a public repository.
    output=Path(a.output)
    with output.open("x",encoding="utf8") as f:
        json.dump({"registry":registry,"items":sink,"now":now()},f)
    print(json.dumps({"approvedSources":len(eligible),"snapshots":len(sink)}))

if __name__ == "__main__":
    main()
