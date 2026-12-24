"""The declared budget and document cap are limits the run obeys, not numbers in a doc.

Both tests move the configured value to something small, run the desk, and check that
the run stops cleanly and says so rather than quietly overspending or over-reading.
"""

from __future__ import annotations

import tempfile
import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction import pipeline
from conviction.adapter import Doc  # noqa: F401
from conviction.config import BUDGET


class BudgetEnforcement(unittest.TestCase):
    def setUp(self):
        self._budget = dict(BUDGET)
        self.out = tempfile.mkdtemp(prefix="conviction-budget-")

    def tearDown(self):
        BUDGET.clear()
        BUDGET.update(self._budget)

    def test_token_budget_stops_the_run_and_says_where(self):
        BUDGET["max_llm_tokens"] = 100  # one company's phrasing spends more than this
        out = pipeline.run("data/stub", self.out)
        self.assertIsNotNone(out["budget"]["stopped_at"])
        self.assertLess(len(out["forecasts"]), out["dataset"]["companies"])
        self.assertIn("token budget of 100", out["budget"]["message"])
        self.assertGreater(out["providers"]["token_ledger"]["spent_tokens"], 0)
        self.assertLessEqual(out["providers"]["token_ledger"]["spent_tokens"], 100 + 5000)

    def test_default_budget_is_not_exhausted_by_the_demo_run(self):
        out = pipeline.run("data/stub", self.out)
        self.assertIsNone(out["budget"]["stopped_at"])
        self.assertIn("not exhausted", out["budget"]["message"])
        self.assertEqual(len(out["forecasts"]), out["dataset"]["companies"])

    def test_document_cap_is_enforced_per_company(self):
        BUDGET["max_docs_per_company"] = 2
        out = pipeline.run("data/stub", self.out)
        self.assertEqual(out["budget"]["max_docs_per_company"], 2)
        self.assertGreater(out["budget"]["documents_dropped_over_cap"], 0)
        self.assertLess(out["budget"]["documents_admitted"], out["dataset"]["documents"])
        # the run still completes: a cap is a limit, not a failure
        self.assertEqual(len(out["forecasts"]), out["dataset"]["companies"])

    def test_news_is_admitted_before_filings(self):
        """A twelve-month filings window must not fill the cap and drop every headline."""
        docs = [
            Doc(
                doc_id=f"F{i}",
                date="2026-01-01",
                kind="filing",
                source="NSE corporate announcements",
                title="filing",
                text="Revenue grew 12% on the year.",
                reliability=0.95,
                company="AAA",
            )
            for i in range(20)
        ] + [
            Doc(
                doc_id=f"N{i}",
                date="2026-01-02",
                kind="news",
                source="Google News RSS",
                title="news",
                text="Broker raises target price.",
                reliability=0.6,
                company="AAA",
            )
            for i in range(5)
        ]
        BUDGET["max_docs_per_company"] = 6
        admitted, dropped, _cap = pipeline._admit_documents(docs)
        kinds = [d.kind for d in admitted]
        self.assertEqual(kinds.count("news"), 5)
        self.assertEqual(kinds.count("filing"), 1)
        self.assertEqual(dropped, 19)

    def test_newest_documents_are_admitted_first(self):
        """A twelve-month filings window must score a name on its recent filings, not its oldest."""
        docs = [
            Doc(
                doc_id=f"F{month}",
                date=f"2026-{month:02d}-01",
                kind="filing",
                source="NSE corporate announcements",
                title="filing",
                text="Revenue grew 12% on the year.",
                reliability=0.95,
                company="AAA",
            )
            for month in range(1, 9)
        ]
        BUDGET["max_docs_per_company"] = 3
        admitted, dropped, _cap = pipeline._admit_documents(docs)
        self.assertEqual(
            sorted(d.date for d in admitted), ["2026-06-01", "2026-07-01", "2026-08-01"]
        )
        self.assertEqual(dropped, 5)


if __name__ == "__main__":
    unittest.main()
