import re
from typing import Iterable

from datasketch import MinHash, MinHashLSH


CITY_ALIASES = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
    "gurgaon": "Gurugram", "gurugram": "Gurugram",
    "bombay": "Mumbai", "mumbai": "Mumbai",
    "noida": "Delhi NCR", "greater noida": "Delhi NCR",
    "delhi": "Delhi NCR", "new delhi": "Delhi NCR",
    "hyderabad": "Hyderabad", "secunderabad": "Hyderabad",
    "chennai": "Chennai", "madras": "Chennai",
    "pune": "Pune",
}


def normalize_location(location: str) -> tuple[list[str], bool, bool]:
    if not location or not location.strip():
        return [], True, True
    lower = location.lower()
    locations: list[str] = []
    for alias, canonical in CITY_ALIASES.items():
        if alias in lower:
            locations.append(canonical)
    remote = bool(re.search(r"\b(wfh|work from anywhere|pan india|remote)\b", lower))
    if remote:
        locations.append("Remote India")
    locations = list(dict.fromkeys(locations))
    return locations or [location.strip()], False, False


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def gatekeeper(job: dict, user: dict) -> tuple[bool, list[str]]:
    text = f"{job.get('title', '')} {job.get('description_text', '')}".lower()
    reasons: list[str] = []
    if re.search(r"\b(active (?:us|eu) citizenship|security clearance|no visa sponsorship)\b", text):
        reasons.append("WORK_AUTH_LOCK")
    if re.search(r"\b(registration fee|security deposit|pay[- ]to[- ]learn|mlm)\b", text):
        reasons.append("PAY_TO_LEARN")
    if re.search(r"\bunpaid.{0,30}(?:4|5|6|7|8|9|10|11|12)[- ]months?\b", text):
        reasons.append("LONG_UNPAID")
    excluded = user.get("excluded_keywords", [])
    if isinstance(excluded, str):
        excluded = __import__("json").loads(excluded)
    if any(keyword.lower() in text for keyword in excluded):
        reasons.append("EXCLUDED_KEYWORD")
    if job.get("min_experience_years", 0) > user.get("max_experience_years", 2):
        reasons.append("EXPERIENCE_LIMIT")
    return not reasons, reasons


def deduplicate_exact(jobs: Iterable[dict]) -> list[dict]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict] = []
    for job in jobs:
        locations = job.get("normalized_locations", [])
        primary = locations[0] if locations else ""
        key = (
            normalize_text(job.get("company", "")),
            normalize_text(job.get("title", "")),
            normalize_text(primary),
        )
        if key not in seen:
            seen.add(key)
            unique.append(job)
    return unique


def fuzzy_deduplicate(jobs: Iterable[dict], threshold: float = 0.6) -> list[dict]:
    lsh = MinHashLSH(threshold=threshold, num_perm=128)
    retained: list[dict] = []
    by_key: dict[str, dict] = {}
    for index, job in enumerate(jobs):
        text = f"{job.get('company','')} {job.get('title','')}"
        fingerprint = MinHash(num_perm=128)
        for word in set(text.lower().split()):
            fingerprint.update(word.encode("utf-8"))
        key = f"job-{index}"
        if lsh.query(fingerprint):
            continue
        lsh.insert(key, fingerprint)
        by_key[key] = job
        retained.append(job)
    return retained
