import asyncio
import hashlib
import re
from urllib.parse import quote, urlparse

import httpx


HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
RETRY_BACKOFF_SECONDS = (0.5, 1.0)


def job_id(source_id: str, external_id: str) -> str:
    return hashlib.sha256(f"{source_id}:{external_id}".encode()).hexdigest()


def extract_greenhouse_token(url: str) -> str:
    match = re.search(r"greenhouse\.io/([^/?#]+)", url)
    return match.group(1) if match else ""


class SourceAdapter:
    def __init__(self, per_host_limit: int = 3):
        self.per_host_limit = per_host_limit
        self._host_semaphores: dict[str, asyncio.Semaphore] = {}

    def _host_semaphore(self, url: str) -> asyncio.Semaphore:
        hostname = urlparse(url).hostname or url
        if hostname not in self._host_semaphores:
            self._host_semaphores[hostname] = asyncio.Semaphore(self.per_host_limit)
        return self._host_semaphores[hostname]

    async def fetch(self, source: dict) -> list[dict]:
        source_type = source["source_type"]
        if source_type == "greenhouse":
            return await self._greenhouse(source)
        if source_type == "lever":
            return await self._lever(source)
        if source_type == "ashby":
            return await self._ashby(source)
        if source_type == "smartrecruiters":
            return await self._smartrecruiters(source)
        if source_type == "workday":
            return await self._workday(source)
        return await self._generic(source)

    async def _request(self, client: httpx.AsyncClient, method: str, url: str, **kwargs):
        host_semaphore = self._host_semaphore(url)
        for attempt in range(len(RETRY_BACKOFF_SECONDS) + 1):
            try:
                async with host_semaphore:
                    response = await client.request(method, url, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504}:
                    if attempt == len(RETRY_BACKOFF_SECONDS):
                        raise httpx.HTTPStatusError("rate limit or upstream failure", request=response.request, response=response)
                    await asyncio.sleep(RETRY_BACKOFF_SECONDS[attempt])
                    continue
                response.raise_for_status()
                return response
            except httpx.TimeoutException:
                if attempt == len(RETRY_BACKOFF_SECONDS):
                    raise
                await asyncio.sleep(RETRY_BACKOFF_SECONDS[attempt])
        raise RuntimeError("request failed")

    async def _greenhouse(self, source: dict) -> list[dict]:
        token = extract_greenhouse_token(source["board_url"]) or source.get("metadata", {}).get("token")
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        baseline = not source.get("baseline_completed", False)
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
            response = await self._request(client, "GET", url)
            payload = response.json()
        return [
            {
                "external_id": str(job["id"]),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": (job.get("location") or {}).get("name", ""),
                "apply_url": job.get("absolute_url", ""),
                "description_text": "" if baseline else job.get("content") or "",
                "source_id": source["id"],
            }
            for job in payload.get("jobs", [])
        ]

    async def _lever(self, source: dict) -> list[dict]:
        site = re.sub(r".*/", "", source["board_url"].rstrip("/"))
        url = f"https://api.lever.co/v0/postings/{site}"
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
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
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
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

    async def _smartrecruiters(self, source: dict) -> list[dict]:
        parsed_url = urlparse(source["board_url"])
        segments = [segment for segment in parsed_url.path.strip("/").split("/") if segment]
        if "companies" in segments:
            company_index = segments.index("companies") + 1
            company = segments[company_index] if company_index < len(segments) else ""
        else:
            company = segments[0] if segments else ""
        if not company:
            raise ValueError(f"Unable to determine SmartRecruiters company from {source['board_url']}")

        url = f"https://api.smartrecruiters.com/v1/companies/{quote(company, safe='')}/postings"
        jobs = []
        offset = 0
        total_found = 1
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
            while offset < total_found:
                response = await self._request(
                    client,
                    "GET",
                    url,
                    params={"limit": 100, "offset": offset},
                )
                payload = response.json()
                postings = payload.get("content", [])
                if not postings:
                    break
                for posting in postings:
                    location = posting.get("location") or {}
                    location_raw = location.get("fullLocation") or ", ".join(
                        part
                        for part in (
                            location.get("city"),
                            location.get("region"),
                            location.get("country"),
                        )
                        if part
                    )
                    external_id = str(posting["id"])
                    jobs.append({
                        "external_id": external_id,
                        "title": posting.get("name", ""),
                        "company": source["company_name"],
                        "location_raw": location_raw,
                        "apply_url": posting.get("applyUrl")
                        or f"https://jobs.smartrecruiters.com/{company}/{external_id}",
                        "description_text": posting.get("description", "") or "",
                        "source_id": source["id"],
                    })
                offset += len(postings)
                total_found = int(payload.get("totalFound", offset))
        return jobs

    async def _workday(self, source: dict) -> list[dict]:
        metadata = source.get("metadata", {})
        parsed_url = urlparse(source["board_url"])
        segments = [segment for segment in parsed_url.path.strip("/").split("/") if segment]
        cxs_index = segments.index("cxs") if "cxs" in segments else -1
        path_tenant = segments[cxs_index + 1] if cxs_index >= 0 and cxs_index + 1 < len(segments) else ""
        path_board = segments[cxs_index + 2] if cxs_index >= 0 and cxs_index + 2 < len(segments) else ""
        hostname_parts = (parsed_url.hostname or "").split(".")
        host_tenant = ""
        if "myworkdayjobs" in hostname_parts:
            tenant_index = hostname_parts.index("myworkdayjobs") - 1
            if tenant_index >= 0 and re.fullmatch(r"wd\d+", hostname_parts[tenant_index]) and tenant_index > 0:
                tenant_index -= 1
            if tenant_index >= 0 and not re.fullmatch(r"wd\d+", hostname_parts[tenant_index]):
                host_tenant = hostname_parts[tenant_index]
        tenant = metadata.get("tenant") or path_tenant or host_tenant
        board = metadata.get("board") or path_board or next(
            (segment for segment in segments if not re.fullmatch(r"en-[A-Za-z]+", segment)),
            "",
        )
        if not tenant or not board:
            return []
        host = parsed_url.netloc or f"{tenant}.wd3.myworkdayjobs.com"
        host_url = f"{parsed_url.scheme or 'https'}://{host}"
        if cxs_index >= 0:
            url = source["board_url"]
        else:
            url = f"{host_url}/wday/cxs/{tenant}/{board}/jobs"
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
            response = await self._request(client, "POST", url, json={"appliedFacets": {}, "limit": 20, "offset": 0})
            payload = response.json()
        return [
            {
                "external_id": str(job["externalPath"]),
                "title": job.get("title", ""),
                "company": source["company_name"],
                "location_raw": job.get("locationsText", ""),
                "apply_url": f"{host_url}/{board}{job.get('externalPath', '')}",
                "description_text": job.get("description", "") or "",
                "source_id": source["id"],
            }
            for job in payload.get("jobPostings", [])
        ]

    async def _generic(self, source: dict) -> list[dict]:
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT, follow_redirects=True, max_redirects=5
        ) as client:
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
