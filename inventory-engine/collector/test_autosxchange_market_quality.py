"""Offline regression checks for honest VIN and photo coverage reporting."""
import unittest

import autosxchange_market_quality as quality


VIN = "2T3P1RFVXPW362703"
BASE = {"vin": VIN, "year": 2023, "make": "Toyota", "model": "RAV4", "price": 25000, "seller": "Example Dealer", "listingUrl": "https://example.invalid/cars/one"}


class PhotoAuditTest(unittest.TestCase):
    def test_duplicate_vin_rows_preserve_every_returned_photo(self):
        result = {"structuredContent": {"results": [dict(BASE, image="https://example.invalid/a.jpg"), dict(BASE, photos=["https://example.invalid/b.jpg", "https://example.invalid/c.jpg"])]}}
        report = quality.audit(result, "offline", verifier=lambda url, blocked: (not url.endswith("c.jpg"), "404" if url.endswith("c.jpg") else None, set()))
        self.assertEqual((report["validUniqueVins"], report["returnedPhotoUrlAssociations"], report["photoUrlsDecoded"]), (1, 3, 2))
        self.assertEqual(report["vehiclesWithAllReturnedPhotosDecoded"], 0)
        self.assertIsNone(report["allSourcePhotosVerified"])

    def test_unreviewed_query_key_is_reported_without_fetching(self):
        ok, error, keys = quality.verify_image("https://example.invalid/a.jpg?photo=front&secret=value", set())
        self.assertEqual((ok, error, keys), (False, "unreviewed_query", {"photo", "secret"}))

    def test_photo_budget_reports_deferred_checks(self):
        photos = [f"https://example.invalid/{n}.jpg" for n in range(31)]
        result = {"structuredContent": {"results": [dict(BASE, photos=photos)]}}
        report = quality.audit(result, "offline", verifier=lambda url, blocked: (True, None, set()))
        self.assertEqual((report["returnedPhotoUrlAssociations"], report["photoUrlsEvaluated"], report["photoUrlsDeferred"]), (31, 30, 1))
        self.assertEqual(report["vehiclesWithAllReturnedPhotosDecoded"], 0)


if __name__ == "__main__":
    unittest.main()
