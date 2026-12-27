import json
import unittest
from travel_agent.uk_reference import DATA, retrieve_uk_reference as search
from travel_agent.validation.workflow import validate


class UKTests(unittest.TestCase):
    def test_public_only(self):
        rows = json.loads(DATA.read_text(encoding="utf8"))
        self.assertEqual(len(rows), 26)
        for row in rows:
            self.assertTrue(row["url"].startswith("https://www.gov.uk/"))
            self.assertNotIn("transfer_human", row["key"])

    def test_country_and_route(self):
        self.assertFalse(search("护照", country="France", route="standard_visitor"))
        self.assertFalse(search("护照", country="GB", route="unknown"))
        hits = search("父母出资和银行流水", country="GB", route="standard_visitor")
        self.assertIn("funds_for_stay", [h["key"] for h in hits])
        self.assertTrue(all(h["route"] == "standard_visitor" and not h["policy_verified"] for h in hits))

    def test_student(self):
        self.assertEqual(search("CAS", country="GB", route="student")[0]["key"], "cas_confirmation")
        self.assertFalse(search("天气", country="GB", route="graduate"))

    def test_missing_funder(self):
        raw = dict(draft=dict(materials=[], procedures=[], unverified_items=["出资来源"]), evidence={})
        self.assertIn("由他人承担", validate(raw, None)["public"])
        self.assertNotIn("由他人承担", validate(raw, None, question="自费旅行")["public"])
