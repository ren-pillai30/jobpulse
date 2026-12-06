import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from jobpulse.db import Database
from jobpulse.pipeline import Pipeline


class FakeAdapter:
    async def fetch(self, _source):
        return [
            {
                "external_id": "job-1",
                "title": "Software Intern",
                "company": "Example Co",
                "location_raw": "Bengaluru",
                "apply_url": "https://example.test/jobs/1",
                "description_text": "Large description that should not be stored on the baseline.",
            }
        ]


class BaselineIngestionTests(unittest.TestCase):
    def test_baseline_bulk_saves_lightweight_rows_without_summarizing(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            db.execute(
                """INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,created_at)
                VALUES(?,?,?,?,?,?)""",
                ("source-1", "Example Co", "greenhouse", "https://boards.greenhouse.io/example", 0, "now"),
            )
            db.execute("INSERT INTO users(id,email) VALUES(?,?)", ("user-1", "user@example.test"))
            pipeline = Pipeline(db)
            pipeline.adapter = FakeAdapter()
            output = StringIO()

            with redirect_stdout(output):
                result = asyncio.run(pipeline.run("fast"))

            job = db.fetchone("SELECT * FROM jobs WHERE external_id=?", ("job-1",))
            source = db.fetchone("SELECT * FROM sources WHERE id=?", ("source-1",))
            self.assertEqual(result["jobs_discovered"], 1)
            self.assertEqual(job["is_baseline"], 1)
            self.assertIsNone(job["description_text"])
            self.assertIsNone(job["embedding"])
            self.assertEqual(source["baseline_completed"], 1)
            self.assertEqual(source["rolling_job_count"], 1)
            self.assertEqual(db.fetchone("SELECT COUNT(*) AS count FROM summaries")["count"], 0)
            self.assertEqual(db.fetchone("SELECT COUNT(*) AS count FROM alerts")["count"], 0)
            self.assertIn("[1/1] Polling Example Co...", output.getvalue())

    def test_empty_source_is_rebaselined_on_next_run(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            db.execute(
                """INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,created_at)
                VALUES(?,?,?,?,?,?)""",
                ("source-1", "Example Co", "greenhouse", "https://boards.greenhouse.io/example", 1, "now"),
            )
            pipeline = Pipeline(db)
            pipeline.adapter = FakeAdapter()

            asyncio.run(pipeline.run("fast"))

            job = db.fetchone("SELECT * FROM jobs WHERE external_id=?", ("job-1",))
            self.assertEqual(job["is_baseline"], 1)
            self.assertIsNone(job["description_text"])

    def test_failed_baseline_insert_does_not_mark_source_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            db.execute(
                """INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,created_at)
                VALUES(?,?,?,?,?,?)""",
                ("source-1", "Example Co", "greenhouse", "https://boards.greenhouse.io/example", 0, "now"),
            )
            db.execute(
                """CREATE TRIGGER reject_baseline BEFORE INSERT ON jobs
                BEGIN SELECT RAISE(ABORT, 'baseline insert failed'); END"""
            )
            row = (
                "job-id", "source-1", "job-1", "Software Intern", "software intern",
                "Example Co", "Bengaluru", "[]", 0, "https://example.test/jobs/1",
                "OPEN", 0, 1, "now", "now",
            )

            with self.assertRaises(sqlite3.IntegrityError):
                db.save_baseline_jobs("source-1", [row], "now")

            source = db.fetchone("SELECT baseline_completed FROM sources WHERE id=?", ("source-1",))
            self.assertEqual(source["baseline_completed"], 0)
            self.assertEqual(db.fetchone("SELECT COUNT(*) AS count FROM jobs")["count"], 0)


if __name__ == "__main__":
    unittest.main()
