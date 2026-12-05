import tempfile
import unittest
from pathlib import Path

from jobpulse.db import Database
from jobpulse.discover import company_name_from_url, extract_ats_links


class DiscoveryCompanyTests(unittest.TestCase):
    def test_extracts_supported_ats_company_names(self):
        markdown = "\n".join(
            [
                "https://boards.greenhouse.io/stripe",
                "https://jobs.lever.co/linear",
                "https://jobs.ashbyhq.com/figma",
                "https://acme.wd3.myworkdayjobs.com/en-US/Careers",
                "https://careers.smartrecruiters.com/Shopify",
            ]
        )
        links = extract_ats_links(markdown)
        names = {source_type: company_name_from_url(url, source_type) for url, source_type in links}
        self.assertEqual(names, {
            "greenhouse": "Stripe",
            "lever": "Linear",
            "ashby": "Figma",
            "workday": "Acme",
            "smartrecruiters": "Shopify",
        })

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


if __name__ == "__main__":
    unittest.main()
