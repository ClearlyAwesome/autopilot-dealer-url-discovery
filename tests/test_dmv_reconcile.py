import unittest, sys
sys.path.insert(0,'src')
from dmv_reconcile import classify,key,location

class ReconcileTests(unittest.TestCase):
    def test_queue(self):
        r=dict(state='NY',city='Albany',name='Example Motors',address='123 Main St')
        seen=set()
        self.assertEqual(classify(r,set(),set(),seen),'website_discovery')
        self.assertEqual(classify(r,set(),set(),seen),'duplicate_license_review')
        self.assertEqual(classify(r,{key(r)},set(),set()),'existing_name_review')
        self.assertEqual(classify(r,set(),{location(r)},set()),'existing_address_review')
        self.assertEqual(classify(dict(r,address=''),set(),set(),set()),'incomplete_identity')
        self.assertEqual(classify(dict(r,website='https://example.com'),set(),set(),set()),'website_review')
