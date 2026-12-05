import unittest

from jobpulse.sources import extract_greenhouse_token


class SourceTests(unittest.TestCase):
    def test_greenhouse_token(self):
        self.assertEqual(extract_greenhouse_token("https://boards.greenhouse.io/example"), "example")


if __name__ == "__main__":
    unittest.main()
