import unittest
import asyncio
from unittest.mock import AsyncMock, patch

from jobpulse.sources import HTTP_TIMEOUT, SourceAdapter, extract_greenhouse_token


class SourceTests(unittest.TestCase):
    def test_greenhouse_token(self):
        self.assertEqual(extract_greenhouse_token("https://boards.greenhouse.io/example"), "example")

    def test_greenhouse_baseline_uses_list_payload_without_description(self):
        class FakeResponse:
            def json(self):
                return {
                    "jobs": [
                        {
                            "id": 42,
                            "title": "Engineer Intern",
                            "location": {"name": "Bengaluru"},
                            "absolute_url": "https://boards.greenhouse.io/example/jobs/42",
                            "content": "Description is not needed for a baseline.",
                        }
                    ]
                }

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

        adapter = SourceAdapter()
        source = {
            "id": "source-1",
            "company_name": "Example Co",
            "source_type": "greenhouse",
            "board_url": "https://boards.greenhouse.io/example",
            "baseline_completed": False,
            "metadata": {},
        }

        async def run():
            with patch("jobpulse.sources.httpx.AsyncClient", return_value=FakeClient()) as async_client, \
                 patch.object(adapter, "_request", new=AsyncMock(return_value=FakeResponse())) as request:
                jobs = await adapter._greenhouse(source)
                self.assertEqual(request.await_count, 1)
                async_client.assert_called_once_with(
                    timeout=HTTP_TIMEOUT,
                    follow_redirects=True,
                    max_redirects=5,
                )
            return jobs

        jobs = asyncio.run(run())
        self.assertEqual(jobs[0]["description_text"], "")
        self.assertEqual(jobs[0]["apply_url"], "https://boards.greenhouse.io/example/jobs/42")

    def test_smartrecruiters_fetch_paginates_and_maps_postings(self):
        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload

            def json(self):
                return self.payload

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

        adapter = SourceAdapter()
        source = {
            "id": "source-2",
            "company_name": "Example Co",
            "source_type": "smartrecruiters",
            "board_url": "https://careers.smartrecruiters.com/ExampleCo",
        }
        responses = [
            FakeResponse({
                "content": [{
                    "id": "job-1",
                    "name": "Software Engineer",
                    "location": {"fullLocation": "Bengaluru, India"},
                }],
                "totalFound": 2,
            }),
            FakeResponse({
                "content": [{
                    "id": "job-2",
                    "name": "Data Engineer",
                    "location": {"city": "Chennai", "country": "India"},
                    "applyUrl": "https://example.test/apply/job-2",
                }],
                "totalFound": 2,
            }),
        ]

        async def run():
            with patch("jobpulse.sources.httpx.AsyncClient", return_value=FakeClient()), \
                 patch.object(adapter, "_request", new=AsyncMock(side_effect=responses)) as request:
                jobs = await adapter.fetch(source)
                self.assertEqual(request.await_count, 2)
                self.assertEqual(request.await_args_list[0].kwargs["params"], {"limit": 100, "offset": 0})
                self.assertEqual(request.await_args_list[1].kwargs["params"], {"limit": 100, "offset": 1})
            return jobs

        jobs = asyncio.run(run())
        self.assertEqual([job["external_id"] for job in jobs], ["job-1", "job-2"])
        self.assertEqual(jobs[0]["location_raw"], "Bengaluru, India")
        self.assertEqual(jobs[0]["apply_url"], "https://jobs.smartrecruiters.com/ExampleCo/job-1")
        self.assertEqual(jobs[1]["apply_url"], "https://example.test/apply/job-2")

    def test_workday_fetch_uses_seeded_endpoint_and_shard(self):
        class FakeResponse:
            def json(self):
                return {
                    "jobPostings": [{
                        "externalPath": "/job/123",
                        "title": "Software Engineer",
                        "locationsText": "Santa Clara, CA",
                    }]
                }

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

        endpoint = "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs"
        adapter = SourceAdapter()
        source = {
            "id": "nvidia",
            "company_name": "NVIDIA",
            "source_type": "workday",
            "board_url": endpoint,
            "metadata": {},
        }

        async def run():
            with patch("jobpulse.sources.httpx.AsyncClient", return_value=FakeClient()), \
                 patch.object(adapter, "_request", new=AsyncMock(return_value=FakeResponse())) as request:
                jobs = await adapter.fetch(source)
                self.assertEqual(request.await_args.args[2], endpoint)
            return jobs

        jobs = asyncio.run(run())
        self.assertEqual(jobs[0]["apply_url"], "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite/job/123")


if __name__ == "__main__":
    unittest.main()
