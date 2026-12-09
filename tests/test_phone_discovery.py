import unittest
from phone_discovery import phone,rights,extract,record
class PhoneTests(unittest.TestCase):
    def test_format(self):
        self.assertEqual(phone("702-555-4412"),"+17025554412")
        self.assertEqual(phone("tel:+1 (702) 555-4412;ext=45"),"+17025554412")
        self.assertEqual(phone("702-555-0100"),"")
        self.assertEqual(phone("123-456-7890"),"")
    def test_rights(self):
        self.assertTrue(rights({"Source ID":"overture:123","Source Provenance":'[{"license":"CDLA-Permissive-2.0"}]'}))
        self.assertFalse(rights({"Source ID":"overture:123","Source Provenance":'[{"license":"Foursquare"}]'}))
        self.assertFalse(rights({"Source ID":"overture:123","Source Provenance":""}))
    def test_sales_not_service(self):
        h='<a href="tel:+17025554412">Sales (702) 555-4412</a><a href="tel:+17025556677">Service (702) 555-6677</a>'
        self.assertEqual(extract(h),("+17025554412","+17025554412"))
    def test_jsonld(self):
        h='<script type="application/ld+json">{"@type":"AutoDealer","telephone":"702-555-4412"}</script>'
        self.assertEqual(extract(h),("+17025554412",""))
    def test_identity(self):
        a=record("123",{"Source ID":"abc","Dealership":"Example","Website":"https://example.com"},"+17025554412","","https://example.com","official_website","published_unverified","2026-12-08")
        self.assertEqual(a["Sheet Row"],"123")
        self.assertEqual(a["Verification"],"published_unverified")
if __name__=="__main__":unittest.main()
