import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jobpulse.db import Database
from jobpulse.discover import SEEDED_SOURCES, company_name_from_url, discover_sources, extract_ats_links


class DiscoveryCompanyTests(unittest.TestCase):
    def test_extracts_supported_ats_company_names(self):
        markdown = "\n".join(
            [
                "https://boards.greenhouse.io/stripe",
                "https://jobs.lever.co/linear",
                "https://jobs.ashbyhq.com/figma",
                "https://acme.wd3.myworkdayjobs.com/en-US/Careers",
                "https://careers.smartrecruiters.com/Shopify",
                "https://jobs.smartrecruiters.com/ExampleCo",
            ]
        )
        links = extract_ats_links(markdown)
        names = {source_type: company_name_from_url(url, source_type) for url, source_type in links}
        self.assertEqual(names, {
            "greenhouse": "Stripe",
            "lever": "Linear",
            "ashby": "Figma",
            "workday": "Acme",
            "smartrecruiters": "ExampleCo",
        })
        smartrecruiters_names = [
            company_name_from_url(url, source_type)
            for url, source_type in links
            if source_type == "smartrecruiters"
        ]
        self.assertEqual(smartrecruiters_names, ["Shopify", "ExampleCo"])
        self.assertIn(
            ("https://careers.smartrecruiters.com/ExampleCo", "smartrecruiters"),
            links,
        )

    def test_upsert_promotes_generic_company_name_by_board_url(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            board_url = "https://boards.greenhouse.io/stripe"
            db.upsert_source({
                "company_name": "Discovered Company",
                "source_type": "greenhouse",
                "board_url": board_url,
            })
            db.upsert_source({
                "company_name": "Stripe",
                "source_type": "greenhouse",
                "board_url": board_url,
            })
            source = db.fetchone("SELECT company_name FROM sources WHERE board_url=?", (board_url,))
            self.assertEqual(source["company_name"], "Stripe")

    def test_discovery_normalizes_existing_smartrecruiters_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(f"sqlite:///{Path(directory) / 'jobpulse.db'}")
            db.init_db()
            db.upsert_source({
                "company_name": "Example Co",
                "source_type": "smartrecruiters",
                "board_url": "https://jobs.smartrecruiters.com/ExampleCo",
            })

            with patch("jobpulse.discover.TRACKER_URLS", ()):
                self.assertEqual(asyncio.run(discover_sources(db)), len(SEEDED_SOURCES))

            source = db.fetchone(
                "SELECT board_url FROM sources WHERE company_name=?",
                ("Example Co",),
            )
            self.assertEqual(
                source["board_url"],
                "https://careers.smartrecruiters.com/ExampleCo",
            )
            nvidia = db.fetchone(
                "SELECT source_type, board_url FROM sources WHERE company_name=?",
                ("NVIDIA",),
            )
            self.assertEqual(nvidia["source_type"], "workday")
            self.assertEqual(
                nvidia["board_url"],
                "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs",
            )
            source_placeholders = ", ".join("?" for _ in SEEDED_SOURCES)
            seeded_count = db.fetchone(
                f"SELECT COUNT(*) AS count FROM sources WHERE company_name IN ({source_placeholders})",
                tuple(company for company, _, _ in SEEDED_SOURCES),
            )
            self.assertEqual(seeded_count["count"], len(SEEDED_SOURCES))


if __name__ == "__main__":
    unittest.main()
