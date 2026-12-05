import unittest
import asyncio
from unittest.mock import AsyncMock, patch

from jobpulse.sources import SourceAdapter, extract_greenhouse_token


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
            with patch("jobpulse.sources.httpx.AsyncClient", return_value=FakeClient()), \
                 patch.object(adapter, "_request", new=AsyncMock(return_value=FakeResponse())) as request:
                jobs = await adapter._greenhouse(source)
                self.assertEqual(request.await_count, 1)
            return jobs

        jobs = asyncio.run(run())
        self.assertEqual(jobs[0]["description_text"], "")
        self.assertEqual(jobs[0]["apply_url"], "https://boards.greenhouse.io/example/jobs/42")


if __name__ == "__main__":
    unittest.main()
