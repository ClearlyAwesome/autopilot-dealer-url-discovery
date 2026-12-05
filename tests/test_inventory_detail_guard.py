import unittest
from discover import detail_url, score, page_ok, inventory_rejected

class InventoryDetailGuardTests(unittest.TestCase):
    def test_detail_routes(self):
        for path in ("/used/2021-Volkswagen-Jetta", "/used/2022-Jeep-Cherokee", "/inventory/used/2022-Jeep-Cherokee", "/vdp/123", "/used-inventory?vin=123", "/used-inventory?stockNumber=123"):
            url = "https://dealer.example" + path
            with self.subTest(path=path):
                self.assertTrue(detail_url(url))
                self.assertEqual(score(url, "Used Inventory", "used"), 0)
                self.assertFalse(page_ok("<h1>Used Inventory</h1>", url, "used"))

    def test_category_routes(self):
        for path in ("/used", "/used-inventory/index.htm", "/used-vehicles/", "/inventory/used", "/searchused.aspx"):
            url = "https://dealer.example" + path
            with self.subTest(path=path):
                self.assertFalse(detail_url(url))
                self.assertTrue(page_ok("<h1>Used Inventory</h1>", url, "used"))

    def test_vehicle_title(self):
        self.assertFalse(page_ok("<h1>2022 Jeep Cherokee</h1>", "https://dealer.example/used-inventory", "used"))

    def test_non_inventory_content(self):
        for path in ("/blog/new-cars", "/used-car-inspection", "/articles/used-inventory", "/car-care/new-vehicles"):
            url = "https://dealer.example" + path
            self.assertTrue(inventory_rejected(url))
            self.assertFalse(page_ok("<h1>Used Inventory</h1>", url, "used"))

    def test_category_title_required(self):
        self.assertFalse(page_ok("<h1>Welcome to our dealership</h1>", "https://dealer.example/used-inventory", "used"))
        self.assertFalse(page_ok("<h1>Used Car Inspection</h1>", "https://dealer.example/used-inventory", "used"))
