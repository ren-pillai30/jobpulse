import unittest

from jobpulse.classify import extract_min_experience
from jobpulse.filters import gatekeeper, normalize_location


class FilterClassifyTests(unittest.TestCase):
    def test_smallest_experience_floor(self):
        self.assertEqual(extract_min_experience("Requires 2 to 4 years of experience. Preferred 5+ years"), 2)
        self.assertEqual(extract_min_experience("No experience required"), 0)

    def test_indian_city_alias(self):
        locations, unspecified, batch = normalize_location("Bangalore / Remote")
        self.assertIn("Bengaluru", locations)
        self.assertIn("Remote India", locations)
        self.assertFalse(unspecified)

    def test_missing_location_passes_with_warning(self):
        locations, unspecified, batch = normalize_location("")
        self.assertTrue(unspecified)

    def test_visa_drop(self):
        allowed, reasons = gatekeeper(
            {"title": "Engineer", "description_text": "Active US citizenship required"},
            {"excluded_keywords": [], "max_experience_years": 2},
        )
        self.assertFalse(allowed)
        self.assertIn("WORK_AUTH_LOCK", reasons)


if __name__ == "__main__":
    unittest.main()
