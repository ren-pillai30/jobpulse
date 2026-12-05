import asyncio
import json
from datetime import datetime, timezone
from typing import Optional

import httpx

from .config import validate_discord_webhook
from .db import Database, utcnow
from .sources import HTTP_TIMEOUT


async def send_discord(webhook_url: str, job: dict, summary: dict) -> bool:
    if not validate_discord_webhook(webhook_url):
        return False
    embed = {
        "title": f"{job['company']} — {job['title']}",
        "description": summary.get("two_sentence_summary", ""),
        "url": job.get("apply_url", ""),
        "fields": [
            {"name": "Match", "value": f"{round(float(job.get('match_score', 0)) * 100)}%", "inline": True},
            {"name": "Location", "value": ", ".join(job.get("normalized_locations", []) or ["Unspecified"]), "inline": True},
            {"name": "Requirements", "value": "\n".join(f"- {item}" for item in summary.get("key_requirements", []))},
        ],
    }
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        response = await client.post(webhook_url, json={"embeds": [embed]}, timeout=10)
        return response.status_code in {200, 204}


async def send_email(api_key: Optional[str], recipient: str, job: dict, summary: dict) -> bool:
    if not api_key:
        return False
    payload = {
        "from": "JobPulse <alerts@resend.dev>",
        "to": [recipient],
        "subject": f"{job['company']} — {job['title']}",
        "html": f"<h2>{job['title']}</h2><p>{summary.get('two_sentence_summary','')}</p><a href=\"{job.get('apply_url','')}\">Apply</a>",
    }
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=10,
        )
        return response.status_code in {200, 201}
