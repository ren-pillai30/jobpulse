import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from .classify import detect_level, detect_track, extract_min_experience, extract_stipend_ctc, extract_batch_years
from .config import Settings
from .db import Database, utcnow
from .filters import deduplicate_exact, fuzzy_deduplicate, gatekeeper, normalize_location
from .notify import send_discord, send_email
from .scoring import rank_candidates
from .sources import SourceAdapter, job_id
from .summarize import summarize_job


class Pipeline:
    def __init__(self, db: Database, settings: Optional[Settings] = None):
        self.db = db
        self.settings = settings or Settings()
        self.adapter = SourceAdapter()

    async def run(self, mode: str = "fast") -> dict:
        started = utcnow()
        run_id = str(uuid.uuid4())
        self.db.execute(
            "INSERT INTO runs(id,mode,started_at) VALUES(?,?,?)",
            (run_id, mode, started),
        )
        stats = {"sources_attempted": 0, "sources_successful": 0, "jobs_discovered": 0, "alerts_dispatched": 0}

        if mode in {"discover"}:
            from .discover import discover_sources
            stats["sources_successful"] = await discover_sources(self.db)
        elif mode in {"cleanup"}:
            stats.update(self.db.prune())
        else:
            sources = self.db.fetchall("SELECT * FROM sources")
            for source_row in sources:
                stats["sources_attempted"] += 1
                source = dict(source_row)
                source["metadata"] = json.loads(source.get("metadata", "{}") or "{}")
                try:
                    jobs = await self.adapter.fetch(source)
                except Exception as exc:
                    self.db.execute(
                        "UPDATE sources SET consecutive_fetch_failures=consecutive_fetch_failures+1 WHERE id=?",
                        (source["id"],),
                    )
                    continue

                rolling = source.get("rolling_job_count", 0) or 0
                if rolling > 0 and len(jobs) < 0.3 * rolling:
                    continue

                stats["sources_successful"] += 1
                stats["jobs_discovered"] += len(jobs)
                fetched_ids: set[str] = set()
                for raw_job in jobs:
                    fetched_ids.add(raw_job["external_id"])
                    text = f"{raw_job.get('title','')} {raw_job.get('description_text','')}"
                    locations, location_unspecified, batch_unspecified = normalize_location(raw_job.get("location_raw", ""))
                    record = {
                        "id": job_id(source["id"], raw_job["external_id"]),
                        "source_id": source["id"],
                        "external_id": raw_job["external_id"],
                        "title": raw_job["title"],
                        "normalized_title": raw_job["title"].lower(),
                        "company": raw_job["company"],
                        "location_raw": raw_job.get("location_raw", ""),
                        "normalized_locations": locations,
                        "is_remote": "remote" in raw_job.get("location_raw", "").lower(),
                        "apply_url": raw_job.get("apply_url", ""),
                        "description_text": raw_job.get("description_text", ""),
                        "min_experience_years": extract_min_experience(text),
                        "target_batches": extract_batch_years(text),
                        "detected_track": detect_track(text),
                        "detected_level": detect_level(text),
                        "stipend_ctc_info": extract_stipend_ctc(text),
                        "status": "OPEN",
                        "consecutive_misses": 0,
                        "is_baseline": 0 if source.get("baseline_completed") else 1,
                    }
                    if location_unspecified:
                        record["location_warning"] = "location_unspecified=true"
                    if batch_unspecified:
                        record["batch_warning"] = "batch_unspecified=true"
                    existing = self.db.fetchone("SELECT * FROM jobs WHERE id=?", (record["id"],))
                    if existing:
                        self.db.execute(
                            "UPDATE jobs SET status='OPEN', consecutive_misses=0, last_seen_at=?, title=?, description_text=?, apply_url=? WHERE id=?",
                            (utcnow(), record["title"], record["description_text"], record["apply_url"], record["id"]),
                        )
                    else:
                        self.db.execute(
                            """INSERT INTO jobs(id,source_id,external_id,title,normalized_title,company,location_raw,normalized_locations,is_remote,apply_url,description_text,min_experience_years,target_batches,detected_track,detected_level,stipend_ctc_info,status,consecutive_misses,is_baseline,first_seen_at,last_seen_at)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (record["id"], record["source_id"], record["external_id"], record["title"], record["normalized_title"], record["company"], record["location_raw"], json.dumps(locations), int(record["is_remote"]), record["apply_url"], record["description_text"], record["min_experience_years"], json.dumps(record["target_batches"]), record["detected_track"], record["detected_level"], record["stipend_ctc_info"], "OPEN", 0, record["is_baseline"], utcnow(), utcnow()),
                        )

                self.db.execute(
                    "UPDATE sources SET baseline_completed=1, rolling_job_count=?, consecutive_fetch_failures=0, last_successful_fetch=? WHERE id=?",
                    (len(jobs), utcnow(), source["id"]),
                )

                for existing_row in self.db.fetchall("SELECT * FROM jobs WHERE source_id=? AND status='OPEN'", (source["id"],)):
                    if existing_row["external_id"] not in fetched_ids:
                        misses = (existing_row["consecutive_misses"] or 0) + 1
                        if misses >= 3:
                            self.db.execute(
                                "UPDATE jobs SET status='CLOSED', consecutive_misses=?, closed_at=? WHERE id=?",
                                (misses, utcnow(), existing_row["id"]),
                            )
                        else:
                            self.db.execute(
                                "UPDATE jobs SET consecutive_misses=? WHERE id=?",
                                (misses, existing_row["id"]),
                            )

            candidates = deduplicate_exact(self.db.fetchall("SELECT * FROM jobs WHERE status='OPEN'"))
            candidates = fuzzy_deduplicate(candidates)
            users = self.db.fetchall("SELECT * FROM users")
            for user_row in users:
                user = dict(user_row)
                for key in ("track_preferences", "level_preferences", "target_locations", "excluded_keywords", "custom_career_urls"):
                    if isinstance(user.get(key), str):
                        user[key] = json.loads(user[key] or "[]")
                passed = []
                for job in candidates:
                    allowed, reasons = gatekeeper(job, user)
                    action = "PASS" if allowed else "DROP"
                    self.db.execute(
                        "INSERT INTO decisions(id,job_id,user_id,action,reason,created_at) VALUES(?,?,?,?,?,?)",
                        (str(uuid.uuid4()), job["id"], user["id"], action, ",".join(reasons) if reasons else "PASS", utcnow()),
                    )
                    if allowed:
                        passed.append(job)
                ranked = rank_candidates(passed, user)
                for job in ranked:
                    summary = summarize_job(self.db, job, self.settings)
                    if job["is_baseline"]:
                        continue
                    sent = False
                    if user.get("discord_notifications_enabled") and user.get("discord_webhook_url"):
                        sent = await send_discord(user["discord_webhook_url"], job, summary)
                        channel = "discord"
                    elif user.get("email_notifications_enabled") and user.get("email"):
                        sent = await send_email(self.settings.resend_api_key, user["email"], job, summary)
                        channel = "email"
                    else:
                        continue
                    self.db.execute(
                        "INSERT INTO alerts(id,job_id,user_id,channel,status,match_score,sent_at,created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (str(uuid.uuid4()), job["id"], user["id"], channel, "SENT" if sent else "FAILED", job["match_score"], utcnow() if sent else None, utcnow()),
                    )
                    if sent:
                        stats["alerts_dispatched"] += 1

        self.db.execute(
            "UPDATE runs SET completed_at=?,sources_attempted=?,sources_successful=?,jobs_discovered=?,alerts_dispatched=?,error_log=NULL WHERE id=?",
            (utcnow(), stats["sources_attempted"], stats["sources_successful"], stats["jobs_discovered"], stats["alerts_dispatched"], run_id),
        )
        return stats
