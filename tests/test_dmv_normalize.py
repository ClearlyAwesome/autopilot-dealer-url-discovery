import unittest
from datetime import date
from src.dmv_normalize import classify, expiry_date

class DMVTests(unittest.TestCase):
    def test_retail(self):
        for code in ('DLN','DLU','DLQ'):
            self.assertEqual(classify('NY',code,'','12/2026',date(2026,12,3)),'retail_candidate_review')
    def test_other(self):
        for code in ('DLW','DLB','DLS','RS','ABK'):
            self.assertEqual(classify('NY',code,'','12/2026',date(2026,12,3)),'other_automotive')
    def test_expiry(self):
        self.assertEqual(expiry_date('02/2028'),date(2028,2,29))
        self.assertEqual(classify('NY','DLU','','11/2026',date(2026,12,3)),'inactive')
        self.assertEqual(classify('NY','DLU','','',date(2026,12,3)),'review_required')
    def test_ct(self):
        self.assertEqual(classify('CT','Used Dealer','','12/31/2026',date(2026,12,3)),'retail_candidate_review')
