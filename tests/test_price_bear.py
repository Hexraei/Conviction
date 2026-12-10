import json
import os
import unittest

from conviction import price_bear

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = {"drawdown_120": -0.108, "rel_strength_20": -0.065, "vol_60": 0.21}


class PriceBear(unittest.TestCase):
    def test_only_facts_against_holding_are_quoted(self):
        calm = {"drawdown_120": -0.01, "rel_strength_20": 0.07, "vol_60": 0.2}
        claims = price_bear.price_claims("X", calm, "d")
        self.assertEqual(claims, [])
        got = price_bear.price_claims("X", STATS, "2026-12-08")
        metrics = [c["passage_id"].split("#")[1] for c in got]
        self.assertEqual(metrics, ["drawdown_120", "rel_strength_20"])

    def test_claims_are_labelled_and_recompute(self):
        for c in price_bear.price_claims("X", STATS, "2026-12-08"):
            self.assertEqual(c["source_kind"], "price_record")
            self.assertTrue(price_bear.verify_price_claim(c, "X", STATS, "2026-12-08"))
            if c["passage_id"].endswith("drawdown_120"):
                moved = dict(STATS, drawdown_120=-0.2)
                self.assertFalse(price_bear.verify_price_claim(c, "X", moved, "2026-12-08"))

    def test_filing_evidence_is_kept_and_price_follows(self):
        bear = {"claims": [{"quote": "q"}], "text": "filing text"}
        out = price_bear.add_to_bear(bear, "X", STATS, "d")
        self.assertEqual(out["claims"][0], {"quote": "q"})
        self.assertTrue(out["text"].startswith("filing text Price record:"))

    def test_committed_run_price_claims_match_its_own_prices(self):
        with open(os.path.join(ROOT, "outputs", "live", "forecast.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        for f in data["forecasts"]:
            for c in f["reasoning"]["bear"]["claims"]:
                if c.get("source_kind") == "price_record":
                    ok = price_bear.verify_price_claim(
                        c, f["company"], f["price_context"], data["as_of"]
                    )
                    self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
