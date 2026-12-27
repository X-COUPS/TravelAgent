import unittest
from unittest.mock import Mock
from flight_contract import search_flights


class FlightContractTest(unittest.TestCase):
    def test_missing_date_does_not_call_provider(self):
        provider = Mock()
        result = search_flights({"departure_start": "2027-05-01"}, provider)
        self.assertEqual(result["status"], "needs_information")
        self.assertEqual(result["missing_fields"], ["departure_end"])
        self.assertIsNone(result["data"])
        provider.assert_not_called()

    def test_provider_unavailable_never_invents_flights(self):
        provider = Mock(side_effect=ConnectionError("offline"))
        result = search_flights({"departure_start": "2027-05-01", "departure_end": "2027-05-07"}, provider)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["data"])
        provider.assert_called_once()

    def test_reversed_dates_do_not_call_provider(self):
        provider = Mock()
        result = search_flights({"departure_start": "2027-05-07", "departure_end": "2027-05-01"}, provider)
        self.assertEqual(result["status"], "invalid_input")
        provider.assert_not_called()

    def test_provider_success_is_not_yet_implemented(self):
        result = search_flights({"departure_start": "2027-05-01", "departure_end": "2027-05-07"}, Mock(return_value=[{"price": 1}]))
        self.assertEqual(result["status"], "not_implemented")
        self.assertIsNone(result["data"])


if __name__ == "__main__":
    unittest.main()
