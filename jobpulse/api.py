import json
import uuid
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import Settings
from .db import Database, utcnow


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
    user_id = payload.id or str(uuid.uuid4())
    db.execute(
        """INSERT INTO users(id,email,discord_webhook_url,track_preferences,level_preferences,target_locations,graduation_year,max_experience_years,custom_career_urls,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
        email=excluded.email,
        discord_webhook_url=excluded.discord_webhook_url,
        track_preferences=excluded.track_preferences,
        level_preferences=excluded.level_preferences,
        target_locations=excluded.target_locations,
        graduation_year=excluded.graduation_year,
        max_experience_years=excluded.max_experience_years,
        custom_career_urls=excluded.custom_career_urls,
        updated_at=excluded.updated_at""",
        (user_id, payload.email, payload.discord_webhook_url, json.dumps(payload.track_preferences), json.dumps(payload.level_preferences), json.dumps(payload.target_locations), payload.graduation_year, payload.max_experience_years, json.dumps(payload.custom_career_urls), utcnow(), utcnow()),
    )
    return {"id": user_id}
