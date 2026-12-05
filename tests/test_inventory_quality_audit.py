import unittest
from inventory_quality_audit import reason

class InventoryQualityAuditTests(unittest.TestCase):
    def test_suspect_vehicle_detail(self):
        self.assertEqual(reason("https://dealer.example/used/2021-Volkswagen-Jetta"), "suspect_vehicle_detail")
        self.assertEqual(reason("https://dealer.example/vdp/123"), "suspect_vehicle_detail")
    def test_suspect_non_inventory(self):
        self.assertEqual(reason("https://dealer.example/used-car-inspection"), "suspect_non_inventory_page")
        self.assertEqual(reason("https://dealer.example/blog/new-cars"), "suspect_non_inventory_page")
    def test_generic_pages_not_flagged(self):
        for path in ("/used", "/used-inventory", "/new-vehicles", "/inventory/used"):
            self.assertEqual(reason("https://dealer.example"+path), "")
