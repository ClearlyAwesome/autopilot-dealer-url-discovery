import unittest
from promote_candidates import recover_host

class RecoveryTests(unittest.TestCase):
    def test_same_host(self):
        self.assertEqual(recover_host('https://dealer.example; https://www.dealer.example/contact'), 'dealer.example')
    def test_ambiguous(self):
        self.assertEqual(recover_host('https://one.example; https://two.example'), '')
    def test_excluded(self):
        self.assertEqual(recover_host('facebook.com; facebook.com'), '')
    def test_single(self):
        self.assertEqual(recover_host('https://dealer.example'), 'dealer.example')
