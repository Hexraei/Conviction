"""The declared budget and document cap are limits the run obeys, not numbers in a doc.

Both tests move the configured value to something small, run the desk, and check that
the run stops cleanly and says so rather than quietly overspending or over-reading.
"""

from __future__ import annotations

import offline  # noqa: F401 - clears any real key before anything else

import os
import tempfile
import unittest

from conviction import pipeline
from conviction.config import BUDGET


class BudgetEnforcement(unittest.TestCase):
    def setUp(self):
        self._budget = dict(BUDGET)
        self.out = tempfile.mkdtemp(prefix="conviction-budget-")

    def tearDown(self):
        BUDGET.clear()
        BUDGET.update(self._budget)

    def test_token_budget_stops_the_run_and_says_where(self):
        BUDGET["max_llm_tokens"] = 100          # one company's phrasing spends more than this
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


if __name__ == "__main__":
    unittest.main()
