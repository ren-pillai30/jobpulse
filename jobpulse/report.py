from typing import Any

from .db import Database


def run_report(db: Database) -> dict[str, Any]:
    runs = db.fetchall("SELECT * FROM runs ORDER BY started_at DESC LIMIT 100")
    open_jobs = db.fetchone("SELECT COUNT(*) AS count FROM jobs WHERE status='OPEN'")
    closed_jobs = db.fetchone("SELECT COUNT(*) AS count FROM jobs WHERE status='CLOSED'")
    return {
        "recent_runs": runs,
        "open_jobs": open_jobs["count"] if open_jobs else 0,
        "closed_jobs": closed_jobs["count"] if closed_jobs else 0,
    }
