import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from .classify import detect_level, detect_track, extract_min_experience, extract_stipend_ctc, extract_batch_years
from .config import Settings
from .db import Database, utcnow
from .filters import deduplicate_exact, fuzzy_deduplicate, gatekeeper, normalize_location
from .notify import send_discord, send_email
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
            self.db.execute(
                """UPDATE sources SET baseline_completed=0
                WHERE NOT EXISTS (
                    SELECT 1 FROM jobs WHERE jobs.source_id=sources.id
                )"""
            )
            sources = self.db.fetchall("SELECT * FROM sources")
            if not sources:
                print("No sources configured.", flush=True)
            stats["sources_attempted"] = len(sources)
            source_items = []
            for source_index, source_row in enumerate(sources, start=1):
                source = dict(source_row)
                source["metadata"] = json.loads(source.get("metadata", "{}") or "{}")
                company = source.get("company_name") or source.get("board_url") or source["id"]
                print(f"[{source_index}/{len(sources)}] Polling {company}...", flush=True)
                source_items.append((source_index, source, company))

            poll_semaphore = asyncio.Semaphore(15)
            completed = 0

            async def poll_source(source: dict, company: str):
                nonlocal completed
                try:
                    async with poll_semaphore:
                        jobs = await self.adapter.fetch(source)
                except Exception as exc:
                    completed += 1
                    print(f"[{completed}/{len(sources)}] {company}: failed ({exc})", flush=True)
                    return exc
                completed += 1
                print(f"[{completed}/{len(sources)}] {company}: {len(jobs)} jobs", flush=True)
                return jobs

            poll_results = await asyncio.gather(
                *(poll_source(source, company) for _, source, company in source_items),
                return_exceptions=True,
            )

            for (source_index, source, company), poll_result in zip(source_items, poll_results):
                if isinstance(poll_result, Exception):
                    self.db.execute(
                        "UPDATE sources SET consecutive_fetch_failures=consecutive_fetch_failures+1 WHERE id=?",
                        (source["id"],),
                    )
                    continue
                if isinstance(poll_result, BaseException):
                    raise poll_result

                jobs = poll_result
                rolling = source.get("rolling_job_count", 0) or 0
                if rolling > 0 and len(jobs) < 0.3 * rolling:
                    print(
                        f"[{source_index}/{len(sources)}] Ignoring truncated response from {company}.",
                        flush=True,
                    )
                    continue

                stats["sources_successful"] += 1
                stats["jobs_discovered"] += len(jobs)
                baseline = not source.get("baseline_completed", False)
                fetched_ids: set[str] = set()
                baseline_rows = []
                source_rows = []
                for raw_job in jobs:
                    location_raw = raw_job.get("location_raw") or ""
                    if baseline:
                        locations, _, _ = normalize_location(location_raw)
                        now = utcnow()
                        baseline_rows.append(
                            (
                                job_id(source["id"], raw_job["external_id"]),
                                source["id"],
                                raw_job["external_id"],
                                raw_job["title"],
                                raw_job["title"].lower(),
                                raw_job["company"],
                                location_raw,
                                json.dumps(locations),
                                int("remote" in location_raw.lower()),
                                raw_job.get("apply_url", ""),
                                "OPEN",
                                0,
                                1,
                                now,
                                now,
                            )
                        )
                        continue

                    fetched_ids.add(raw_job["external_id"])
                    description = raw_job.get("description_text", "")
                    text = f"{raw_job.get('title','')} {description}"
                    locations, _, _ = normalize_location(location_raw)
                    fetched_at = utcnow()
                    source_rows.append(
                        (
                            job_id(source["id"], raw_job["external_id"]),
                            source["id"],
                            raw_job["external_id"],
                            raw_job["title"],
                            raw_job["title"].lower(),
                            raw_job["company"],
                            location_raw,
                            json.dumps(locations),
                            int("remote" in location_raw.lower()),
                            raw_job.get("apply_url", ""),
                            description,
                            extract_min_experience(text),
                            json.dumps(extract_batch_years(text)),
                            detect_track(text),
                            detect_level(text),
                            extract_stipend_ctc(text),
                            "OPEN",
                            0,
                            0,
                            fetched_at,
                            fetched_at,
                        )
                    )

                if baseline:
                    self.db.save_baseline_jobs(source["id"], baseline_rows, utcnow())
                    print(
                        f"[{source_index}/{len(sources)}] Baseline saved for {company} ({len(jobs)} jobs).",
                        flush=True,
                    )
                    continue

                self.db.save_source_jobs(source["id"], source_rows, fetched_ids, utcnow())

            candidates = deduplicate_exact(
                self.db.fetchall("SELECT * FROM jobs WHERE status='OPEN' AND is_baseline=0")
            )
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
                if passed:
                    from .scoring import rank_candidates

                    ranked = rank_candidates(passed, user)
                else:
                    ranked = []
                for job in ranked:
                    if job["is_baseline"]:
                        continue
                    summary = summarize_job(self.db, job, self.settings)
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
