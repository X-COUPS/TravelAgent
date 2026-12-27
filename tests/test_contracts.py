import unittest
from travel_agent.contracts import unavailable

class ContractTests(unittest.TestCase):
    def test_stub_never_claims_verified_data(self):
        for name in ("visa", "flights", "transit", "hotels"):
            result = unavailable(name)
            self.assertEqual(result["status"], "not_implemented")
            self.assertFalse(result["verified"])
            self.assertIsNone(result["data"])
            self.assertEqual(result["sources"], [])
