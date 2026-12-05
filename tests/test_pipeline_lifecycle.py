import asyncio
import tempfile
import unittest

from jobpulse.db import Database
from jobpulse.feedback import rocchio_update


class PipelineLifecycleTests(unittest.TestCase):
    def test_silent_baseline_insert_and_reopen(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as file:
            db = Database(f"sqlite:///{file.name}")
        db.init_db()
        db.execute(
            "INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,rolling_job_count,created_at) VALUES(?,?,?,?,?,?,?)",
            ("source", "Test", "greenhouse", "https://boards.greenhouse.io/test", 0, 1, "2026-01-01"),
        )
        db.execute(
            "INSERT INTO jobs(id,source_id,external_id,title,company,status,is_baseline,consecutive_misses,first_seen_at,last_seen_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("job", "source", "1", "Intern", "Test", "OPEN", 1, 0, "2026-01-01", "2026-01-01"),
        )
        job = db.fetchone("SELECT * FROM jobs WHERE id='job'")
        self.assertEqual(job["is_baseline"], 1)
        db.execute("UPDATE jobs SET status='OPEN', consecutive_misses=0 WHERE id='job'")
        self.assertEqual(db.fetchone("SELECT status FROM jobs WHERE id='job'")["status"], "OPEN")

    def test_rocchio_feedback_update(self):
        vector = rocchio_update([1.0, 0.0], [[0.0, 1.0]], [[1.0, 0.0]])
        self.assertEqual(len(vector), 2)


if __name__ == "__main__":
    unittest.main()
