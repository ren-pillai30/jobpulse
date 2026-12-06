import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jobpulse.db import Database


class FakeResult:
    rowcount = 0

    def fetchone(self):
        return {"value": 1}

    def fetchall(self):
        return [{"value": 1}]


class FakeConnection:
    def __init__(self):
        self.statements = []

    def execute(self, sql, params):
        self.statements.append((sql, params))
        return FakeResult()

    def commit(self):
        pass


class DatabaseTests(unittest.TestCase):
    def test_init_db_adds_posted_at_to_existing_jobs_table(self):
        with TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'test.db'}")
            with db.connect() as conn:
                conn.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, first_seen_at TEXT)")
                conn.commit()

            db.init_db()

            columns = db.fetchall("PRAGMA table_info(jobs)")
            self.assertIn("posted_at", [column["name"] for column in columns])

    def test_postgres_helpers_translate_placeholders(self):
        db = Database("postgresql://example")
        connection = FakeConnection()

        @contextmanager
        def fake_connect():
            yield connection

        with patch.object(db, "connect", fake_connect):
            db.execute("UPDATE jobs SET status=? WHERE id=?", ("OPEN", "job"))
            self.assertEqual(db.fetchone("SELECT ? AS value", (1,)), {"value": 1})
            self.assertEqual(db.fetchall("SELECT ? AS value", (1,)), [{"value": 1}])

        self.assertEqual(
            connection.statements,
            [
                ("UPDATE jobs SET status=%s WHERE id=%s", ("OPEN", "job")),
                ("SELECT %s AS value", (1,)),
                ("SELECT %s AS value", (1,)),
            ],
        )

    def test_smartrecruiters_like_pattern_is_parameterized_for_postgres(self):
        db = Database("postgresql://example")
        connection = FakeConnection()
        class EmptyResult:
            def fetchall(self):
                return []

        @contextmanager
        def fake_connect():
            yield connection

        def execute(sql, params):
            connection.statements.append((sql, params))
            return EmptyResult()

        connection.execute = execute
        with patch.object(db, "connect", fake_connect):
            db.normalize_smartrecruiters_sources()

        self.assertEqual(
            connection.statements,
            [
                (
                    """SELECT id, board_url FROM sources
                WHERE board_url LIKE %s""",
                    ("%://jobs.smartrecruiters.com/%",),
                )
            ],
        )

    def test_sqlite_upsert_syntax(self):
        with TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'test.db'}")
            db.init_db()
            db.execute(
                """INSERT INTO summaries(job_id,two_sentence_summary) VALUES(?,?)
                ON CONFLICT(job_id) DO UPDATE SET two_sentence_summary=excluded.two_sentence_summary""",
                ("job", "first"),
            )
            db.execute(
                """INSERT INTO summaries(job_id,two_sentence_summary) VALUES(?,?)
                ON CONFLICT(job_id) DO UPDATE SET two_sentence_summary=excluded.two_sentence_summary""",
                ("job", "updated"),
            )
            row = db.fetchone("SELECT two_sentence_summary FROM summaries WHERE job_id=?", ("job",))
            self.assertEqual(row["two_sentence_summary"], "updated")


if __name__ == "__main__":
    unittest.main()
