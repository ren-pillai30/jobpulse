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
 first_seen_at TEXT, posted_at TEXT, last_seen_at TEXT, closed_at TEXT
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
        self._connections = set()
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
                from psycopg.rows import dict_row
                conn = psycopg.connect(self.database_url, row_factory=dict_row)
            except Exception as exc:
                raise RuntimeError("Neon/PostgreSQL connection is unavailable") from exc
            self._connections.add(conn)
            try:
                yield conn
            finally:
                self._connections.discard(conn)
                conn.close()
        else:
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            self._connections.add(conn)
            try:
                yield conn
            finally:
                self._connections.discard(conn)
                conn.close()

    def close(self) -> None:
        for conn in tuple(self._connections):
            conn.close()
            self._connections.discard(conn)

    def init_db(self) -> None:
        if self.postgres:
            with self.connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
                    postgres_schema = SCHEMA.replace("profile_embedding TEXT", "profile_embedding vector(384)")
                    postgres_schema = postgres_schema.replace("embedding TEXT", "embedding vector(384)")
                    for statement in postgres_schema.split(";"):
                        statement = statement.strip()
                        if statement:
                            cursor.execute(statement)
                    cursor.execute("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS posted_at TEXT")
                    cursor.execute(
                        "CREATE INDEX IF NOT EXISTS jobs_embedding_hnsw "
                        "ON jobs USING hnsw (embedding vector_cosine_ops)"
                    )
                conn.commit()
            return
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            job_columns = conn.execute("PRAGMA table_info(jobs)").fetchall()
            if not any(column["name"] == "posted_at" for column in job_columns):
                conn.execute("ALTER TABLE jobs ADD COLUMN posted_at TEXT")
            conn.commit()

    def _execute(self, conn, sql: str, params: Iterable[Any] = ()):
        if self.postgres:
            sql = sql.replace("?", "%s")
        return conn.execute(sql, tuple(params))

    def _executemany(self, conn, sql: str, params: Iterable[Iterable[Any]]) -> None:
        if self.postgres:
            sql = sql.replace("?", "%s")
            with conn.cursor() as cursor:
                cursor.executemany(sql, [tuple(row) for row in params])
            return
        conn.executemany(sql, [tuple(row) for row in params])

    def execute(self, sql: str, params: Iterable[Any] = ()) -> None:
        with self.connect() as conn:
            self._execute(conn, sql, params)
            conn.commit()

    def executemany(self, sql: str, params: Iterable[Iterable[Any]]) -> None:
        with self.connect() as conn:
            self._executemany(conn, sql, params)
            conn.commit()

    def save_baseline_jobs(
        self,
        source_id: str,
        rows: Iterable[Iterable[Any]],
        fetched_at: str,
    ) -> None:
        rows = [tuple(row) for row in rows]
        sql = """INSERT INTO jobs(
            id,source_id,external_id,title,normalized_title,company,location_raw,
            normalized_locations,is_remote,apply_url,status,consecutive_misses,
            is_baseline,first_seen_at,last_seen_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            normalized_title=excluded.normalized_title,
            company=excluded.company,
            location_raw=excluded.location_raw,
            normalized_locations=excluded.normalized_locations,
            is_remote=excluded.is_remote,
            apply_url=excluded.apply_url,
            status='OPEN',
            consecutive_misses=0,
            is_baseline=1,
            description_text=NULL,
            embedding=NULL,
            last_seen_at=excluded.last_seen_at,
            closed_at=NULL"""
        with self.connect() as conn:
            if rows:
                self._executemany(conn, sql, rows)
            self._execute(
                conn,
                """UPDATE sources SET baseline_completed=1, rolling_job_count=?,
                consecutive_fetch_failures=0, last_successful_fetch=? WHERE id=?""",
                (len(rows), fetched_at, source_id),
            )
            conn.commit()

    def save_source_jobs(
        self,
        source_id: str,
        rows: Iterable[Iterable[Any]],
        fetched_external_ids: set[str],
        fetched_at: str,
    ) -> None:
        rows = [tuple(row) for row in rows]
        sql = """INSERT INTO jobs(
            id,source_id,external_id,title,normalized_title,company,location_raw,
            normalized_locations,is_remote,apply_url,description_text,min_experience_years,
            target_batches,detected_track,detected_level,stipend_ctc_info,status,
            consecutive_misses,is_baseline,first_seen_at,last_seen_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            normalized_title=excluded.normalized_title,
            company=excluded.company,
            location_raw=excluded.location_raw,
            normalized_locations=excluded.normalized_locations,
            is_remote=excluded.is_remote,
            apply_url=excluded.apply_url,
            description_text=excluded.description_text,
            min_experience_years=excluded.min_experience_years,
            target_batches=excluded.target_batches,
            detected_track=excluded.detected_track,
            detected_level=excluded.detected_level,
            stipend_ctc_info=excluded.stipend_ctc_info,
            status='OPEN',
            consecutive_misses=0,
            last_seen_at=excluded.last_seen_at,
            closed_at=NULL"""
        with self.connect() as conn:
            if rows:
                self._executemany(conn, sql, rows)
            self._execute(
                conn,
                """UPDATE sources SET baseline_completed=1, rolling_job_count=?,
                consecutive_fetch_failures=0, last_successful_fetch=? WHERE id=?""",
                (len(rows), fetched_at, source_id),
            )
            open_jobs = self._execute(
                conn,
                "SELECT id,external_id,consecutive_misses,closed_at FROM jobs WHERE source_id=? AND status='OPEN'",
                (source_id,),
            ).fetchall()
            missing_updates = []
            for job in open_jobs:
                if job["external_id"] in fetched_external_ids:
                    continue
                misses = (job["consecutive_misses"] or 0) + 1
                closed = misses >= 3
                missing_updates.append(
                    (misses, "CLOSED" if closed else "OPEN", fetched_at if closed else job["closed_at"], job["id"])
                )
            if missing_updates:
                self._executemany(
                    conn,
                    "UPDATE jobs SET consecutive_misses=?,status=?,closed_at=? WHERE id=?",
                    missing_updates,
                )
            conn.commit()

    def fetchall(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = self._execute(conn, sql, params).fetchall()
            return [dict(row) for row in rows]

    def fetchone(self, sql: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = self._execute(conn, sql, params).fetchone()
            return dict(row) if row else None

    def upsert_source(self, source: dict[str, Any]) -> None:
        self.execute(
            """INSERT INTO sources(id,company_name,source_type,board_url,metadata,created_at)
            VALUES(?,?,?,?,?,?)
            ON CONFLICT(board_url) DO UPDATE SET
                company_name=CASE
                    WHEN sources.company_name='Discovered Company'
                        OR sources.company_name IS NULL
                        OR sources.company_name=''
                    THEN excluded.company_name
                    ELSE sources.company_name
                END,
                source_type=excluded.source_type,
                metadata=excluded.metadata""",
            (str(uuid.uuid4()), source["company_name"], source["source_type"], source["board_url"], json.dumps(source.get("metadata", {})), utcnow()),
        )

    def normalize_smartrecruiters_sources(self) -> None:
        with self.connect() as conn:
            legacy_sources = self._execute(
                conn,
                """SELECT id, board_url FROM sources
                WHERE board_url LIKE ?""",
                ("%://jobs.smartrecruiters.com/%",),
            ).fetchall()
            for source in legacy_sources:
                normalized_url = source["board_url"].replace(
                    "://jobs.smartrecruiters.com/",
                    "://careers.smartrecruiters.com/",
                    1,
                )
                canonical = self._execute(
                    conn,
                    "SELECT id FROM sources WHERE board_url=?",
                    (normalized_url,),
                ).fetchone()
                if canonical and canonical["id"] != source["id"]:
                    self._execute(
                        conn,
                        "UPDATE jobs SET source_id=? WHERE source_id=?",
                        (canonical["id"], source["id"]),
                    )
                    self._execute(conn, "DELETE FROM sources WHERE id=?", (source["id"],))
                else:
                    self._execute(
                        conn,
                        "UPDATE sources SET board_url=? WHERE id=?",
                        (normalized_url, source["id"]),
                    )
            conn.commit()

    def prune(self) -> dict[str, int]:
        from datetime import timedelta
        cutoff_jobs = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        cutoff_decisions = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
        with self.connect() as conn:
            jobs = self._execute(
                conn,
                "SELECT id FROM jobs WHERE status='CLOSED' AND COALESCE(closed_at,'') < ?",
                (cutoff_jobs,),
            ).fetchall()
            job_ids = [row["id"] for row in jobs]
            for job_id in job_ids:
                self._execute(conn, "UPDATE jobs SET description_text=NULL, embedding=NULL WHERE id=?", (job_id,))
            summaries_deleted = self._execute(
                conn,
                "DELETE FROM summaries WHERE job_id IN (SELECT id FROM jobs WHERE status='CLOSED' AND COALESCE(closed_at,'') < ?)",
                (cutoff_jobs,),
            ).rowcount
            decisions_deleted = self._execute(
                conn,
                "DELETE FROM decisions WHERE created_at < ?", (cutoff_decisions,)
            ).rowcount
            conn.commit()
        return {"jobs_pruned": len(job_ids), "summaries_deleted": summaries_deleted, "decisions_deleted": decisions_deleted}
