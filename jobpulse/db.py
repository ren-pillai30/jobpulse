import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE, discord_webhook_url TEXT,
 email_notifications_enabled INTEGER DEFAULT 1, discord_notifications_enabled INTEGER DEFAULT 1,
 track_preferences TEXT DEFAULT '[]', level_preferences TEXT DEFAULT '[]',
 target_locations TEXT DEFAULT '[]', graduation_year INTEGER, max_experience_years INTEGER DEFAULT 2,
 excluded_keywords TEXT DEFAULT '[]', custom_career_urls TEXT DEFAULT '[]',
 quiet_hours_start INTEGER, quiet_hours_end INTEGER, daily_alert_cap INTEGER DEFAULT 15,
 profile_embedding TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sources (
 id TEXT PRIMARY KEY, company_name TEXT, source_type TEXT, board_url TEXT UNIQUE,
 metadata TEXT DEFAULT '{}', baseline_completed INTEGER DEFAULT 0, rolling_job_count INTEGER DEFAULT 0,
 consecutive_fetch_failures INTEGER DEFAULT 0, last_successful_fetch TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, source_id TEXT, external_id TEXT, title TEXT, normalized_title TEXT,
 company TEXT, location_raw TEXT, normalized_locations TEXT DEFAULT '[]', is_remote INTEGER DEFAULT 0,
 apply_url TEXT, description_text TEXT, min_experience_years INTEGER DEFAULT 0,
 target_batches TEXT DEFAULT '[]', detected_track TEXT, detected_level TEXT,
 stipend_ctc_info TEXT, embedding TEXT, status TEXT DEFAULT 'OPEN',
 consecutive_misses INTEGER DEFAULT 0, is_baseline INTEGER DEFAULT 0,
 first_seen_at TEXT, last_seen_at TEXT, closed_at TEXT
);
CREATE TABLE IF NOT EXISTS summaries (
 job_id TEXT PRIMARY KEY, two_sentence_summary TEXT, key_requirements TEXT,
 generated_by TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
 id TEXT PRIMARY KEY, job_id TEXT, user_id TEXT, action TEXT, reason TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
 id TEXT PRIMARY KEY, job_id TEXT, user_id TEXT, channel TEXT, status TEXT,
 match_score REAL, sent_at TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
 id TEXT PRIMARY KEY, job_id TEXT, user_id TEXT, action TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, mode TEXT, started_at TEXT, completed_at TEXT,
 sources_attempted INTEGER DEFAULT 0, sources_successful INTEGER DEFAULT 0,
 jobs_discovered INTEGER DEFAULT 0, alerts_dispatched INTEGER DEFAULT 0, error_log TEXT
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, database_url: str = "sqlite:///./jobpulse.db"):
        self.database_url = database_url
        self.postgres = database_url.startswith("postgres")
        if not self.postgres:
            path = database_url.removeprefix("sqlite:///")
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.path = path

    @contextmanager
    def connect(self):
        if self.postgres:
            try:
                import psycopg
                conn = psycopg.connect(self.database_url)
            except Exception as exc:
                raise RuntimeError("Neon/PostgreSQL connection is unavailable") from exc
            try:
                yield conn
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()

    def init_db(self) -> None:
        if self.postgres:
            with self.connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
                    for statement in SCHEMA.split(";"):
                        statement = statement.strip()
                        if statement:
                            cursor.execute(statement)
                    cursor.execute(
                        "CREATE INDEX IF NOT EXISTS jobs_embedding_hnsw "
                        "ON jobs USING hnsw ((embedding::text::vector(384)))"
                    )
                conn.commit()
            return
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            conn.commit()

    def execute(self, sql: str, params: Iterable[Any] = ()) -> None:
        with self.connect() as conn:
            conn.execute(sql, tuple(params))
            conn.commit()

    def fetchall(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]

    def fetchone(self, sql: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row else None

    def upsert_source(self, source: dict[str, Any]) -> None:
        existing = self.fetchone("SELECT * FROM sources WHERE board_url = ?", (source["board_url"],))
        if existing:
            self.execute(
                "UPDATE sources SET company_name=?, source_type=?, metadata=? WHERE board_url=?",
                (source["company_name"], source["source_type"], json.dumps(source.get("metadata", {})), source["board_url"]),
            )
            return
        self.execute(
            "INSERT INTO sources(id,company_name,source_type,board_url,metadata,created_at) VALUES(?,?,?,?,?,?)",
            (str(uuid.uuid4()), source["company_name"], source["source_type"], source["board_url"], json.dumps(source.get("metadata", {})), utcnow()),
        )

    def prune(self) -> dict[str, int]:
        from datetime import timedelta
        cutoff_jobs = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        cutoff_decisions = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
        with self.connect() as conn:
            jobs = conn.execute(
                "SELECT id FROM jobs WHERE status='CLOSED' AND COALESCE(closed_at,'') < ?",
                (cutoff_jobs,),
            ).fetchall()
            job_ids = [row["id"] for row in jobs]
            for job_id in job_ids:
                conn.execute("UPDATE jobs SET description_text=NULL, embedding=NULL WHERE id=?", (job_id,))
            summaries_deleted = conn.execute(
                "DELETE FROM summaries WHERE job_id IN (SELECT id FROM jobs WHERE status='CLOSED' AND COALESCE(closed_at,'') < ?)",
                (cutoff_jobs,),
            ).rowcount
            decisions_deleted = conn.execute(
                "DELETE FROM decisions WHERE created_at < ?", (cutoff_decisions,)
            ).rowcount
            conn.commit()
        return {"jobs_pruned": len(job_ids), "summaries_deleted": summaries_deleted, "decisions_deleted": decisions_deleted}
