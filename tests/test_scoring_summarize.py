import unittest

from jobpulse.feedback import normalize, rocchio_update
from jobpulse.scoring import heuristic_score, skill_gap
from jobpulse.summarize import regex_summary


class ScoringSummarizeTests(unittest.TestCase):
    def test_heuristic_baseline(self):
        score = heuristic_score(
            {"title": "Backend Engineer", "description_text": "Python Go Docker"},
            {"track_preferences": ["backend"], "track_preferences": ["backend"]},
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 1)

    def test_skill_gap(self):
        gap = skill_gap("Python React Docker", ["Python"])
        self.assertIn("React", gap["missing"])

    def test_regex_summary(self):
        summary, requirements, provider = regex_summary("Build APIs with Python and Docker. Work with React.", "Engineer")
        self.assertIn("Build APIs", summary)
        self.assertGreaterEqual(len(requirements), 3)
        self.assertEqual(provider, "regex")

    def test_rocchio_normalized(self):
        vector = rocchio_update([1.0, 0.0], [[0.0, 1.0]], [[1.0, 0.0]])
        self.assertAlmostEqual(sum(value * value for value in vector), 1.0)


if __name__ == "__main__":
    unittest.main()
