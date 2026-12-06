import asyncio
import json
import subprocess
import sys
import types
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from jobpulse import discover, scoring
from jobpulse.sources import HTTP_TIMEOUT, SourceAdapter


class PerformanceStartupTests(unittest.TestCase):
    def test_pipeline_polls_sources_concurrently(self):
        from jobpulse.db import Database
        from jobpulse.pipeline import Pipeline
        from pathlib import Path
        from tempfile import TemporaryDirectory

        class FakeAdapter:
            active = 0
            maximum_active = 0

            async def fetch(self, _source):
                self.active += 1
                self.maximum_active = max(self.maximum_active, self.active)
                await asyncio.sleep(0)
                self.active -= 1
                return []

        with TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            for index in range(2):
                db.execute(
                    """INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,created_at)
                    VALUES(?,?,?,?,?,?)""",
                    (f"source-{index}", f"Company {index}", "greenhouse", f"https://boards.greenhouse.io/company-{index}", 0, "now"),
                )
            pipeline = Pipeline(db)
            adapter = FakeAdapter()
            pipeline.adapter = adapter
            result = asyncio.run(pipeline.run("fast"))

        self.assertEqual(result["sources_attempted"], 2)
        self.assertEqual(adapter.maximum_active, 2)

    def test_pipeline_records_a_failed_concurrent_poll_without_stopping_others(self):
        from jobpulse.db import Database
        from jobpulse.pipeline import Pipeline
        from pathlib import Path
        from tempfile import TemporaryDirectory

        class FakeAdapter:
            async def fetch(self, source):
                if source["id"] == "source-0":
                    raise RuntimeError("temporary source error")
                return []

        with TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            for index in range(2):
                db.execute(
                    """INSERT INTO sources(id,company_name,source_type,board_url,baseline_completed,created_at)
                    VALUES(?,?,?,?,?,?)""",
                    (f"source-{index}", f"Company {index}", "greenhouse", f"https://boards.greenhouse.io/company-{index}", 0, "now"),
                )
            pipeline = Pipeline(db)
            pipeline.adapter = FakeAdapter()
            result = asyncio.run(pipeline.run("fast"))

            failure_count = db.fetchone(
                "SELECT consecutive_fetch_failures FROM sources WHERE id=?",
                ("source-0",),
            )["consecutive_fetch_failures"]

        self.assertEqual(result["sources_attempted"], 2)
        self.assertEqual(result["sources_successful"], 1)
        self.assertEqual(failure_count, 1)

    def test_cli_import_is_fast_and_does_not_load_model_packages(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import json,sys,time; start=time.perf_counter(); import jobpulse.main; "
                "print(json.dumps({'seconds':time.perf_counter()-start,"
                "'torch':'torch' in sys.modules,"
                "'sentence_transformers':'sentence_transformers' in sys.modules,"
                "'fastapi':'fastapi' in sys.modules}))",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        status = json.loads(result.stdout)
        self.assertLess(status["seconds"], 1.0)
        self.assertFalse(status["torch"])
        self.assertFalse(status["sentence_transformers"])
        self.assertFalse(status["fastapi"])

    def test_model_constructors_are_lazy(self):
        scoring._load_embedder.cache_clear()
        scoring._load_cross_encoder.cache_clear()
        calls = []

        class Vector(list):
            def tolist(self):
                return list(self)

        class FakeEmbedder:
            def __init__(self, _model):
                calls.append("embedder")

            def encode(self, text):
                if isinstance(text, list):
                    return [Vector([0.1, 0.2]) for _ in text]
                return Vector([0.1, 0.2])

        class FakeCrossEncoder:
            def __init__(self, _model):
                calls.append("cross-encoder")

            def predict(self, pairs):
                return [float(index) for index, _ in enumerate(pairs)]

        fake_module = types.ModuleType("sentence_transformers")
        fake_module.SentenceTransformer = FakeEmbedder
        fake_module.CrossEncoder = FakeCrossEncoder

        try:
            with patch.dict(sys.modules, {"sentence_transformers": fake_module}):
                self.assertEqual(calls, [])
                self.assertEqual(scoring.embed("role"), [0.1, 0.2])
                self.assertEqual(calls, ["embedder"])
                self.assertEqual(scoring.rerank("query", ["a", "b"]), [("b", 1.0), ("a", 0.0)])
                self.assertEqual(calls, ["embedder", "cross-encoder"])
        finally:
            scoring._load_embedder.cache_clear()
            scoring._load_cross_encoder.cache_clear()

    def test_strict_http_timeout_and_two_retries(self):
        self.assertEqual(
            (HTTP_TIMEOUT.connect, HTTP_TIMEOUT.read, HTTP_TIMEOUT.write, HTTP_TIMEOUT.pool),
            (5.0, 10.0, 5.0, 5.0),
        )
        calls = []
        delays = []

        class Response:
            status_code = 503
            request = None

            def raise_for_status(self):
                pass

        class SuccessResponse(Response):
            status_code = 200

        class FakeClient:
            async def request(self, method, url, **kwargs):
                calls.append((method, url, kwargs))
                return Response() if len(calls) < 3 else SuccessResponse()

        async def record_sleep(delay):
            delays.append(delay)

        async def run():
            with patch("jobpulse.sources.asyncio.sleep", record_sleep):
                response = await SourceAdapter()._request(FakeClient(), "GET", "https://example.test")
                self.assertEqual(response.status_code, 200)

        asyncio.run(run())
        self.assertEqual(len(calls), 3)
        self.assertEqual(delays, [0.5, 1.0])

    def test_per_host_source_limit_is_three(self):
        adapter = SourceAdapter(per_host_limit=3)
        state = {"active": 0, "maximum": 0}

        class Response:
            status_code = 200

            def raise_for_status(self):
                pass

        class FakeClient:
            async def request(self, *_args, **_kwargs):
                state["active"] += 1
                state["maximum"] = max(state["maximum"], state["active"])
                await asyncio.sleep(0)
                state["active"] -= 1
                return Response()

        async def run():
            await asyncio.gather(
                *(adapter._request(FakeClient(), "GET", "https://boards-api.greenhouse.io/jobs") for _ in range(9))
            )

        asyncio.run(run())
        self.assertEqual(state["maximum"], 3)

    def test_discovery_fetches_concurrently_and_reports_progress(self):
        state = {"active": 0, "max_active": 0}

        class Response:
            text = "https://boards.greenhouse.io/example"

            def raise_for_status(self):
                pass

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                pass

            async def get(self, _url):
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                await asyncio.sleep(0)
                state["active"] -= 1
                return Response()

        class FakeDatabase:
            def normalize_smartrecruiters_sources(self):
                pass

            def upsert_source(self, _source):
                pass

        output = StringIO()

        async def run():
            with patch.object(discover, "TRACKER_URLS", ("source-1", "source-2")), \
                 patch.object(discover.httpx, "AsyncClient", return_value=FakeClient()):
                return await discover.discover_sources(FakeDatabase())

        with redirect_stdout(output):
            discovered = asyncio.run(run())
        self.assertEqual(discovered, len(discover.SEEDED_SOURCES) + 2)
        self.assertEqual(state["max_active"], 2)
        self.assertEqual(output.getvalue().count("Finished polling"), 2)


if __name__ == "__main__":
    unittest.main()
