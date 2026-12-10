"""The reasoning view must be checkable, not decorative.

Two things are worth testing here: that every company carries the three cases and a
judge line, and that every quote shown in the debate is one the citation verifier
accepted. If a quote in the reasoning view is not in citations.json, the view would be
claiming something the desk never verified.
"""

from __future__ import annotations

import json
import tempfile
import unittest

from conviction.price_bear import verify_price_claim
from pathlib import Path

import offline  # noqa: F401 - clears any real key before anything else

from conviction import pipeline, report

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "conviction" / "web" / "index.html").read_text(encoding="utf-8")
SCRIPT = (ROOT / "conviction" / "web" / "app.js").read_text(encoding="utf-8")


class ReasoningContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="conviction-reasoning-")
        cls.result = pipeline.run("data/stub", cls.out)
        report.write(cls.result, cls.out)
        cls.citations = json.loads(Path(cls.out, "citations.json").read_text())
        cls.verified_quotes = {c["quote"] for c in cls.citations["verified"]}

    def test_every_company_carries_a_reasoning_block(self):
        model_sides = {"bull": 0, "bear": 0, "risk": 0}
        for forecast in self.result["forecasts"]:
            reasoning = forecast.get("reasoning")
            self.assertIsNotNone(reasoning, f"{forecast['company']} has no reasoning")
            for side in ("bull", "bear", "risk"):
                self.assertIn(side, reasoning)
                # each side says who argued it, so the page never needs one label for the
                # whole debate
                self.assertIn(reasoning[side]["argued_by"], ("model", "rules"))
                if reasoning[side]["argued_by"] == "model":
                    model_sides[side] += 1
            self.assertTrue(reasoning["judge_reason"])
        # this run has no key and no cache, so no side may claim the model wrote it
        self.assertEqual(model_sides, {"bull": 0, "bear": 0, "risk": 0})

    def test_every_quoted_claim_was_verified(self):
        checked = 0
        for forecast in self.result["forecasts"]:
            reasoning = forecast["reasoning"]
            for side in ("bull", "bear"):
                for claim in reasoning[side]["claims"]:
                    if claim.get("source_kind") == "price_record":
                        # a price fact has no passage; it holds if the prices reproduce it
                        self.assertTrue(
                            verify_price_claim(
                                claim,
                                forecast["company"],
                                forecast["price_context"],
                                self.result["as_of"],
                            )
                        )
                        continue
                    self.assertIn(
                        claim["quote"],
                        self.verified_quotes,
                        f"{forecast['company']} {side} quotes a claim the verifier did not accept",
                    )
                    self.assertTrue(claim["passage_id"])
                    self.assertTrue(claim["doc_id"])
                    self.assertIsInstance(claim["reliability"], float)
                    checked += 1
        self.assertGreater(checked, 0, "no claims were checked at all")

    def test_judge_line_names_the_probability_and_the_band(self):
        for forecast in self.result["forecasts"]:
            line = forecast["reasoning"]["judge_reason"]
            self.assertIn(f"{forecast['probability']:.1%}", line)
            self.assertIn(forecast["reasoning"]["stance"], line)
            self.assertIn("0.58", line)
            self.assertIn("0.42", line)

    def test_reasoning_survives_the_static_export(self):
        from conviction import export

        site = tempfile.mkdtemp(prefix="conviction-reasoning-site-")
        path = export.export(self.result, self.out, site)
        html = Path(path).read_text(encoding="utf-8")
        self.assertIn('"reasoning"', html)
        self.assertIn("pick-company", html)


class ReasoningPage(unittest.TestCase):
    def test_the_picker_is_labelled(self):
        self.assertIn('<label for="pick-company">', PAGE)
        self.assertIn('id="pick-company"', PAGE)

    def test_three_side_containers_exist(self):
        for side in ("side-bull", "side-bear", "side-risk"):
            self.assertIn(f'id="{side}"', PAGE)

    def test_claims_are_escaped_in_the_view(self):
        start = SCRIPT.index("function claimHtml")
        end = SCRIPT.index("function renderReasoning")
        block = SCRIPT[start:end]
        self.assertIn("esc(claim.quote)", block)
        self.assertIn("safeUrl(claim.source_url)", block)


if __name__ == "__main__":
    unittest.main()
