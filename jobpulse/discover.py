import re
from typing import Iterable

import httpx

from .db import Database


TRACKER_URLS = (
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/README.md",
)


def greenhouse_dorks(location: str = "India") -> list[str]:
    return [
        f'site:boards.greenhouse.io ("{location}" OR "Bengaluru" OR "Remote") ("Intern" OR "Engineer" OR "Graduate")',
        'site:jobs.lever.co ("India" OR "Remote") ("Software" OR "Developer")',
        'site:jobs.ashbyhq.com ("India" OR "Bengaluru")',
        'site:myworkdayjobs.com/en-US/ ("India")',
    ]


def extract_ats_links(markdown: str) -> list[tuple[str, str]]:
    patterns = (
        (r"https://boards\.greenhouse\.io/([^/)\s]+)", "greenhouse"),
        (r"https://jobs\.lever\.co/([^/)\s]+)", "lever"),
        (r"https://jobs\.ashbyhq\.com/([^/)\s]+)", "ashby"),
    )
    found: list[tuple[str, str]] = []
    for pattern, source_type in patterns:
        for match in re.finditer(pattern, markdown):
            found.append((match.group(0), source_type))
    return list(dict.fromkeys(found))


async def discover_sources(db: Database) -> int:
    count = 0
    async with httpx.AsyncClient(timeout=20) as client:
        for url in TRACKER_URLS:
            try:
                response = await client.get(url)
                response.raise_for_status()
                for board_url, source_type in extract_ats_links(response.text):
                    db.upsert_source({
                        "company_name": "Discovered Company",
                        "source_type": source_type,
                        "board_url": board_url,
                        "metadata": {},
                    })
                    count += 1
            except httpx.HTTPError:
                continue
    return count
