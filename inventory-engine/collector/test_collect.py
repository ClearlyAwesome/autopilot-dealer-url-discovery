import unittest
from datetime import datetime, timedelta, timezone
from scrapy.http import HtmlResponse, Request
from collect import approved_sources, challenge, metadata, InventorySpider

class CollectorTests(unittest.TestCase):
    def source(self):
        return {"sourceId":"fixture","dealerId":"fixture","state":"NV","status":"approved","kind":"permitted_page","evidenceRef":"synthetic","approvedBy":"test","automatedCollection":True,"consumerDisplay":True,"expiresAt":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),"urls":["https://example.invalid/new","https://example.invalid/used"]}
    def test_empty(self):
        self.assertEqual(approved_sources([]),[])
    def test_scope(self):
        self.assertEqual(approved_sources([{**self.source(),"consumerDisplay":False}]),[])
    def test_origin(self):
        with self.assertRaises(ValueError):
            approved_sources([{**self.source(),"urls":["https://a.example/new","https://b.example/used"]}])
    def test_state(self):
        with self.assertRaises(ValueError):
            approved_sources([{**self.source(),"state":"XX"}])
    def test_challenge(self):
        self.assertTrue(challenge(HtmlResponse(url="https://example.invalid/",body=b"<title>Access Denied</title>",encoding="utf-8")))
    def test_metadata(self):
        data=metadata('<script type="application/ld+json">{"@type":"Car","vehicleIdentificationNumber":"1M8GDM9AXKP042788"}</script>',"https://example.invalid/")
        self.assertEqual(data["json-ld"][0]["vehicleIdentificationNumber"],"1M8GDM9AXKP042788")
    def test_robots_denial(self):
        source=self.source(); sink=[]; spider=InventorySpider([source],sink)
        r=HtmlResponse(url="https://example.invalid/robots.txt",body=b"User-agent: *\nDisallow: /",encoding="utf-8",request=Request("https://example.invalid/robots.txt"))
        self.assertEqual(list(spider.robots_checked(r,source)),[])
        self.assertEqual(len(sink),2)
    def test_block_stops_origin(self):
        source=self.source();sink=[];spider=InventorySpider([source],sink)
        r=HtmlResponse(url=source["urls"][0],status=403,body=b"",encoding="utf-8")
        self.assertEqual(list(spider.page(r,source,source["urls"])),[])
        self.assertEqual(len(sink),2)
        self.assertTrue(all(x["snapshot"]["challenge"] for x in sink))

if __name__ == "__main__":
    unittest.main()
