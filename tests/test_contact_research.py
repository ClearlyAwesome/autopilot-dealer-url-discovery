import json
import unittest
from contact_research import allowed_row, email_class, parse_page, research
class ContactResearchTests(unittest.TestCase):
    def row(self):
        return {"Source ID": "overture:demo", "Source Release": "2026-11-18.0", "Source Provenance": json.dumps([{"license":"CC0-1.0", "provider":"overture"}]), "Country":"US", "State":"NV", "City":"Las Vegas", "Dealership":"Demo Motors", "Website":"https://demo-motors.com"}
    def test_rights(self):
        r = self.row()
        self.assertTrue(allowed_row(r))
        for provenance in ("[]", "invalid", '[{"license":"CC0-1.0"},{"license":"proprietary"}]', '[{"license":"CC0-1.0","provider":"Foursquare"}]'):
            self.assertFalse(allowed_row(dict(r, **{"Source Provenance":provenance})))
        self.assertFalse(allowed_row(dict(r, **{"Source Release":"other"})))
    def test_address_class(self):
        self.assertIsNone(email_class("sales@lasvegas.com", "https://demo-motors.com", "Las Vegas"))
        self.assertIsNone(email_class("person@demo-motors.com", "https://demo-motors.com", "Las Vegas"))
        self.assertEqual(email_class("sales@demo-motors.com", "https://demo-motors.com", "Las Vegas"), ("sales_candidate","dealer_domain_candidate"))
        self.assertEqual(email_class("bdc@group.com", "https://demo-motors.com", "Las Vegas"), ("internet_bdc_candidate","external_domain_review"))
    def test_form_and_platform(self):
        html = '<script src="https://assets.dealeron.com/foo.js">sales@unrelated.com</script><a href="mailto:sales@demo-motors.com">Sales</a><form><input name="email"><textarea name="message"></textarea></form><a href="/service/contact">Service</a>'
        emails, links, form = parse_page(html, "https://demo-motors.com/contact", "Las Vegas")
        self.assertEqual(len(emails), 1)
        self.assertEqual(links, [])
        self.assertEqual(form["platform"], "DealerOn")
        self.assertEqual(form["verification"], "contact_form_markup_observed_not_submitted")
    def test_unknown_form(self):
        _, _, form = parse_page("<p>Contact us</p>", "https://demo-motors.com/contact", "Las Vegas")
        self.assertEqual(form["platform"], "unknown")
        self.assertEqual(form["verification"], "contact_page_observed_form_unconfirmed")
    def test_research_does_not_submit_and_rejects_redirect(self):
        r = self.row()
        calls = []
        def fake(url):
            calls.append(url)
            return ('<a href="/contact">Contact</a>' if len(calls)==1 else '<form><input name="email"><textarea name="message"></textarea></form>', url)
        result = research(r, fake)
        self.assertEqual(calls, [r["Website"], r["Website"]+"/contact"])
        self.assertFalse(result["delivery_authorized"])
        self.assertEqual(result["contact_reuse_status"], "review_required")
        self.assertEqual(len(result["forms"]), 1)
        self.assertEqual(research(r, lambda url: ("<a href='mailto:sales@other.com'>Sales</a>", "https://other.com"))["emails"], [])
if __name__ == "__main__":
    unittest.main()
