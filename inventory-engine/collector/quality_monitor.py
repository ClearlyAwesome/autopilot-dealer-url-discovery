"""Spidermon checks for inventory evaluation statistics."""
from spidermon import Monitor, MonitorSuite, monitors
@monitors.name("Inventory quality")
class InventoryQuality(Monitor):
    def test_valid_vins(self):
        rows=self.data.stats.get("inventory/rows",0)
        valid=self.data.stats.get("inventory/valid_vins",0)
        self.assertGreater(rows,0,"No inventory rows")
        self.assertGreaterEqual(valid/rows,0.95,"VIN quality below threshold")
    def test_photo_coverage(self):
        valid=self.data.stats.get("inventory/valid_vins",0)
        photos=self.data.stats.get("inventory/vins_with_photos",0)
        self.assertGreater(valid,0,"No valid VINs")
        self.assertGreaterEqual(photos/valid,0.95,"Photo coverage below target")
class InventoryQualitySuite(MonitorSuite):
    monitors=[InventoryQuality]
