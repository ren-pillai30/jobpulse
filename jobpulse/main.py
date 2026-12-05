import argparse
import asyncio
import json
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import Settings, validate_discord_webhook
from .db import Database
from .pipeline import Pipeline


app = FastAPI(title="JobPulse")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class UserPayload(BaseModel):
    id: Optional[str] = None
    email: str
    discord_webhook_url: Optional[str] = None
    track_preferences: list[str] = []
    level_preferences: list[str] = []
    target_locations: list[str] = []
    graduation_year: Optional[int] = None
    max_experience_years: int = 2
    custom_career_urls: list[str] = []


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/jobs")
def jobs(database_url: Optional[str] = None):
    settings = Settings(database_url=database_url) if database_url else Settings()
    db = Database(settings.database_url)
    db.init_db()
    return db.fetchall("SELECT * FROM jobs WHERE status='OPEN' ORDER BY last_seen_at DESC")


@app.post("/api/users")
def create_user(payload: UserPayload, database_url: Optional[str] = None):
    settings = Settings(database_url=database_url) if database_url else Settings()
    db = Database(settings.database_url)
    db.init_db()
    from .db import utcnow
    import uuid
    user_id = payload.id or str(uuid.uuid4())
    db.execute(
        "INSERT OR REPLACE INTO users(id,email,discord_webhook_url,track_preferences,level_preferences,target_locations,graduation_year,max_experience_years,custom_career_urls,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (user_id, payload.email, payload.discord_webhook_url, json.dumps(payload.track_preferences), json.dumps(payload.level_preferences), json.dumps(payload.target_locations), payload.graduation_year, payload.max_experience_years, json.dumps(payload.custom_career_urls), utcnow(), utcnow()),
    )
    return {"id": user_id}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobpulse")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    validate = sub.add_parser("validate")
    validate.add_argument("webhook")
    run = sub.add_parser("run")
    run.add_argument("--mode", choices=["fast", "sweep", "discover", "cleanup"], default="fast")
    sub.add_parser("discover")
    sub.add_parser("cleanup")
    sub.add_parser("report")
    sub.add_parser("export-labels")
    sub.add_parser("eval")
    sub.add_parser("serve")
    return parser


def cli():
    args = build_parser().parse_args()
    settings = Settings()
    db = Database(settings.database_url)

    if args.command == "init-db":
        db.init_db()
        print("Database initialized")
    elif args.command == "validate":
        print("valid" if validate_discord_webhook(args.webhook) else "invalid")
    elif args.command in {"run", "discover"}:
        db.init_db()
        mode = "discover" if args.command == "discover" else args.mode
        print(json.dumps(asyncio.run(Pipeline(db, settings).run(mode))))
    elif args.command == "cleanup":
        db.init_db()
        print(json.dumps(db.prune()))
    elif args.command == "report":
        db.init_db()
        print(json.dumps(db.fetchall("SELECT mode, started_at, completed_at, jobs_discovered, alerts_dispatched FROM runs ORDER BY started_at DESC LIMIT 20")))
    elif args.command == "serve":
        import uvicorn
        uvicorn.run("jobpulse.main:app", host="0.0.0.0", port=8000, reload=False)

