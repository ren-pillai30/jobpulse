import asyncio
import hashlib
import random
import re
from typing import Callable, Iterable

import httpx


def job_id(source_id: str, external_id: str) -> str:
    return hashlib.sha256(f"{source_id}:{external_id}".encode()).hexdigest()


def extract_greenhouse_token(url: str) -> str:
    match = re.search(r"greenhouse\.io/([^/?#]+)", url)
    return match.group(1) if match else ""


class SourceAdapter:
    def __init__(self, timeout: float = 20.0):
        self.timeout = timeout

    async def fetch(self, source: dict) -> list[dict]:
        source_type = source["source_type"]
        if source_type == "greenhouse":
            return await self._greenhouse(source)
        if source_type == "lever":
            return await self._lever(source)
        if source_type == "ashby":
            return await self._ashby(source)
        if source_type == "workday":
            return await self._workday(source)
        return await self._generic(source)

    async def _request(self, client: httpx.AsyncClient, method: str, url: str, **kwargs):
        for attempt, delay in enumerate((1, 2, 4)):
            try:
                response = await client.request(method, url, timeout=self.timeout, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504}:
                    if attempt == 2:
                        raise httpx.HTTPStatusError("rate limit or upstream failure", request=response.request, response=response)
                    await asyncio.sleep(delay)
                    continue
                response.raise_for_status()
                return response
            except httpx.TimeoutException:
                if attempt == 2:
                    raise
                await asyncio.sleep(delay)
        raise RuntimeError("request failed")

    async def _greenhouse(self, source: dict) -> list[dict]:
        token = extract_greenhouse_token(source["board_url"]) or source.get("metadata", {}).get("token")
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        async with httpx.AsyncClient() as client:
            response = await self._request(client, "GET", url)
            payload = response.json()
        return [
            {
                "external_id": str(job["id"]),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": (job.get("location") or {}).get("name", ""),
                "apply_url": job.get("absolute_url", ""),
                "description_text": job.get("content") or "",
                "source_id": source["id"],
            }
            for job in payload.get("jobs", [])
        ]

    async def _lever(self, source: dict) -> list[dict]:
        site = re.sub(r".*/", "", source["board_url"].rstrip("/"))
        url = f"https://api.lever.co/v0/postings/{site}"
        async with httpx.AsyncClient() as client:
            payload = (await self._request(client, "GET", url)).json()
        return [
            {
                "external_id": str(job["id"]),
                "title": job.get("text", ""),
                "company": source["company_name"],
                "location_raw": job.get("categories", {}).get("location", ""),
                "apply_url": job.get("hostedUrl", ""),
                "description_text": job.get("descriptionPlain", "") or "",
                "source_id": source["id"],
            }
            for job in payload
        ]

    async def _ashby(self, source: dict) -> list[dict]:
        token = re.sub(r".*/", "", source["board_url"].rstrip("/"))
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        async with httpx.AsyncClient() as client:
            payload = (await self._request(client, "GET", url)).json()
        jobs = payload.get("jobs", payload if isinstance(payload, list) else [])
        return [
            {
                "external_id": str(job["id"]),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": job.get("location", ""),
                "apply_url": job.get("jobUrl", "") or job.get("applyUrl", ""),
                "description_text": job.get("descriptionPlain", "") or "",
                "source_id": source["id"],
            }
            for job in jobs
        ]

    async def _workday(self, source: dict) -> list[dict]:
        metadata = source.get("metadata", {})
        tenant = metadata.get("tenant", "")
        board = metadata.get("board", "")
        if not tenant or not board:
            return []
        url = f"https://{tenant}.wd3.myworkdayjobs.com/wday/cxs/{tenant}/{board}/jobs"
        async with httpx.AsyncClient() as client:
            response = await self._request(client, "POST", url, json={"appliedFacets": {}, "limit": 20, "offset": 0})
            payload = response.json()
        return [
            {
                "external_id": str(job["externalPath"]),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": job.get("locationsText", ""),
                "apply_url": f"https://{tenant}.wd3.myworkdayjobs.com/{board}{job.get('externalPath','')}",
                "description_text": job.get("description", "") or "",
                "source_id": source["id"],
            }
            for job in payload.get("jobPostings", [])
        ]

    async def _generic(self, source: dict) -> list[dict]:
        async with httpx.AsyncClient() as client:
            response = await self._request(client, "GET", source["board_url"])
            payload = response.json()
        jobs = payload if isinstance(payload, list) else payload.get("jobs", [])
        return [
            {
                "external_id": str(job.get("id", index)),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": job.get("location", ""),
                "apply_url": job.get("apply_url", "") or job.get("url", ""),
                "description_text": job.get("description", "") or "",
                "source_id": source["id"],
            }
            for index, job in enumerate(jobs)
        ]
