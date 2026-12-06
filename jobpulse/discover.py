import asyncio
import re
from urllib.parse import urlparse

import httpx

from .db import Database
from .sources import HTTP_TIMEOUT


TRACKER_URLS = (
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/README.md",
)

SEEDED_SOURCES: tuple[tuple[str, str, str], ...] = (
    ("Groww", "greenhouse", "https://boards.greenhouse.io/groww"),
    ("InMobi", "greenhouse", "https://boards.greenhouse.io/inmobi"),
    ("Stripe", "greenhouse", "https://boards.greenhouse.io/stripe"),
    ("CRED", "lever", "https://jobs.lever.co/cred"),
    ("Meesho", "lever", "https://jobs.lever.co/meesho"),
    ("Composio", "ashby", "https://jobs.ashbyhq.com/composio"),
    ("NVIDIA", "workday", "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs"),
    ("Freshworks", "smartrecruiters", "https://careers.smartrecruiters.com/Freshworks"),
    ("Swiggy", "smartrecruiters", "https://careers.smartrecruiters.com/Swiggy"),
    ("NielsenIQ", "smartrecruiters", "https://careers.smartrecruiters.com/NielsenIQ"),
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
        (r"https?://boards\.greenhouse\.io/[^/)\s?#]+", "greenhouse"),
        (r"https?://jobs\.lever\.co/[^/)\s?#]+", "lever"),
        (r"https?://jobs\.ashbyhq\.com/[^/)\s?#]+", "ashby"),
        (r"https?://[^/\s)]+\.myworkdayjobs\.com(?:/[^)\s]*)?", "workday"),
        (
            r"https?://(?:(?:careers|jobs)\.smartrecruiters\.com/[^/\s)]+|"
            r"api\.smartrecruiters\.com/v1/companies/[^/\s)]+)",
            "smartrecruiters",
        ),
    )
    found: list[tuple[str, str]] = []
    for pattern, source_type in patterns:
        for match in re.finditer(pattern, markdown):
            url = match.group(0).rstrip(".,;]")
            if source_type == "smartrecruiters":
                url = normalize_smartrecruiters_url(url)
            found.append((url, source_type))
    return list(dict.fromkeys(found))


def normalize_smartrecruiters_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.hostname and parsed.hostname.lower() == "jobs.smartrecruiters.com":
        return parsed._replace(netloc="careers.smartrecruiters.com").geturl()
    return url


def company_name_from_url(url: str, source_type: str) -> str:
    parsed = urlparse(url)
    segments = [segment for segment in parsed.path.strip("/").split("/") if segment]

    if source_type == "workday":
        host_parts = (parsed.hostname or "").split(".")
        if "myworkdayjobs" in host_parts:
            company_index = host_parts.index("myworkdayjobs") - 1
            host_slug = host_parts[company_index] if company_index >= 0 else ""
            if re.fullmatch(r"wd\d+", host_slug) and company_index > 0:
                company_index -= 1
                host_slug = host_parts[company_index]
            if host_slug and not re.fullmatch(r"wd\d+", host_slug):
                slug = host_slug
            else:
                slug = next((segment for segment in segments if not re.fullmatch(r"en-[A-Za-z]+", segment)), "")
        else:
            slug = ""
    elif source_type == "smartrecruiters" and "companies" in segments:
        company_index = segments.index("companies") + 1
        slug = segments[company_index] if company_index < len(segments) else ""
    else:
        slug = segments[0] if segments else ""

    if not slug:
        hostname = (parsed.hostname or "").split(".")
        slug = hostname[0] if hostname else "Unknown Company"
    words = re.sub(r"[-_]+", " ", slug).split()
    return " ".join(word[:1].upper() + word[1:] for word in words) or "Unknown Company"


async def discover_sources(db: Database) -> int:
    count = 0
    db.normalize_smartrecruiters_sources()
    for company_name, source_type, board_url in SEEDED_SOURCES:
        db.upsert_source({
            "company_name": company_name,
            "source_type": source_type,
            "board_url": board_url,
            "metadata": {},
        })
        count += 1

    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
    ) as client:
        async def fetch_tracker(index: int, url: str):
            parsed_url = urlparse(url)
            source_name = parsed_url.path.strip("/").split("/")[0] or parsed_url.hostname or url
            print(f"[{index}/{len(TRACKER_URLS)}] Polling {source_name}...", flush=True)
            try:
                response = await client.get(url)
                response.raise_for_status()
                print(f"[{index}/{len(TRACKER_URLS)}] Finished polling {source_name}.", flush=True)
                return response.text
            except Exception:
                print(f"[{index}/{len(TRACKER_URLS)}] Poll failed for {source_name}.", flush=True)
                raise

        results = await asyncio.gather(
            *(fetch_tracker(index, url) for index, url in enumerate(TRACKER_URLS, start=1)),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                continue
            for board_url, source_type in extract_ats_links(result):
                db.upsert_source({
                    "company_name": company_name_from_url(board_url, source_type),
                    "source_type": source_type,
                    "board_url": board_url,
                    "metadata": {},
                })
                count += 1
    return count
