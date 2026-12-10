"""A claim whose direction contradicts its passage is blocked; the number check is untouched."""

from __future__ import annotations

import os
import unittest
from unittest import mock

import offline  # noqa: F401 - clears any real key before anything else

from conviction.adapter import Doc
from conviction.citations import DIRECTION_REASON, Claim, direction_conflict, entailment_blocks
from conviction.citations import verify
from conviction.corpus import Corpus, chunk_document
from conviction.llm import verify_model_claims


def _corpus(text: str) -> tuple[Corpus, str]:
    doc = Doc("D1", "2026-01-01", "filing", "nse", "t", text, 0.95, "ACME")
    corpus = Corpus(chunk_document(doc))
    return corpus, corpus.passages[0].passage_id


def _claim(corpus, pid, quote, text=None, kind="statement", side="bull") -> Claim:
    return verify(
        Claim("c", text or quote, "D1", pid, quote, (0, 0), kind=kind, side=side), corpus
    )


class Direction(unittest.TestCase):
    def test_bull_on_a_fall_is_blocked_with_the_reason(self):
        q = "Revenue fell 8% and margins contracted during the quarter."
        corpus, pid = _corpus(q)
        got = _claim(corpus, pid, q)
        self.assertFalse(got.verified)
        self.assertEqual(got.check, DIRECTION_REASON)

    def test_bear_on_a_rise_is_blocked(self):
        q = "Profit rose strongly and revenue grew to a record high."
        corpus, pid = _corpus(q)
        self.assertEqual(_claim(corpus, pid, q, side="bear").check, DIRECTION_REASON)
        self.assertEqual(_claim(corpus, pid, q, side="risk").check, DIRECTION_REASON)

    def test_agreeing_side_and_sideless_cards_pass(self):
        q = "Profit rose strongly and revenue grew to a record high."
        corpus, pid = _corpus(q)
        self.assertTrue(_claim(corpus, pid, q, side="bull").verified)
        self.assertTrue(_claim(corpus, pid, q, side="").verified)

    def test_mixed_passage_is_left_alone(self):
        q = "Revenue grew 12% but margins contracted and profit fell."
        self.assertIsNone(direction_conflict("bull", q))
        self.assertIsNone(direction_conflict("bear", q))
        self.assertIsNone(direction_conflict("bear", "Strong growth, but cost pressure and risks."))

    def test_negation_flips_the_cue(self):
        self.assertIsNone(direction_conflict("bear", "There was no growth and no improvement."))
        self.assertEqual(
            direction_conflict("bull", "The firm did not grow and margins were not improved."),
            DIRECTION_REASON,
        )

    def test_number_check_still_fails_first_and_unchanged(self):
        q = "Revenue fell 8% in the quarter and losses widened."
        corpus, pid = _corpus(q)
        got = _claim(corpus, pid, q, text="Revenue fell 9%", kind="number")
        self.assertFalse(got.verified)
        self.assertIn("numbers ['9'] do not appear anywhere in the cited passage", got.check)

    def test_model_claims_record_the_reason_per_claim(self):
        corpus, pid = _corpus("x")
        card = type("Card", (), {})()
        card.card_id, card.passage_id, card.doc_id = "k1", pid, "D1"
        card.quote = "Profit rose strongly and sales grew."
        card.signal, card.reliability = 1.0, 0.9
        pack = type("Pack", (), {"cards": [card]})()
        claims = [{"card_id": "k1", "quote": "Profit rose strongly"}]
        ok, blocked = verify_model_claims(claims, pack, "bear")
        self.assertEqual(ok, [])
        self.assertEqual(blocked[0]["reason"], DIRECTION_REASON)
        self.assertEqual(len(verify_model_claims(claims, pack, "bull")[0]), 1)


class EntailmentHook(unittest.TestCase):
    def test_off_by_default_makes_no_call(self):
        calls = []
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CONVICTION_ENTAIL", None)
            self.assertFalse(entailment_blocks("c", "p", ask=lambda s, u: calls.append(1) or "no"))
            self.assertFalse(entailment_blocks("c", "p"))
        self.assertEqual(calls, [])

    def test_flag_without_a_key_does_nothing(self):
        with mock.patch.dict(os.environ, {"CONVICTION_ENTAIL": "1"}):
            self.assertFalse(entailment_blocks("c", "p"))

    def test_injected_no_blocks_and_yes_passes(self):
        with mock.patch.dict(os.environ, {"CONVICTION_ENTAIL": "1"}):
            self.assertTrue(entailment_blocks("c", "p", ask=lambda s, u: "No."))
            self.assertFalse(entailment_blocks("c", "p", ask=lambda s, u: "yes"))


if __name__ == "__main__":
    unittest.main()
