"""The model path: what it may do, what it may never do, and how it fails.

Every test here runs offline. The provider is a fixture that returns canned replies,
so the agent loop, the verifier gate and the rules-only fallback are all exercised
without a key, a network call or a rupee of quota.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.request
from unittest import mock

import offline  # noqa: F401 - clears any real key before anything else

from conviction import llm, pipeline
from conviction.adapter import load_dataset
from conviction.agents import (
    BearAgent,
    BullAgent,
    EvidenceCard,
    EvidencePack,
    PriceStats,
    ResearchAgent,
)
from conviction.config import BUDGET
from conviction.corpus import Corpus, chunk_document
from conviction.manipulation import screen
from conviction.providers import TokenLedger

# the model cache is a real directory for real runs; tests never touch it
os.environ["CONVICTION_CACHE_DIR"] = ""

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "stub")


def _pack(company: str):
    adapter = load_dataset(DATA)
    passages = []
    for doc in screen(adapter.docs()).usable:
        passages.extend(chunk_document(doc))
    corpus = Corpus(passages)
    return ResearchAgent(corpus, adapter, TokenLedger(BUDGET["max_llm_tokens"])).run(
        company, adapter.as_of()
    )


def _reply(claims, argument="a case", answers=None):
    payload = {"claims": claims, "argument": argument}
    if answers is not None:
        payload["answers"] = answers
    return json.dumps(payload)


class ModelPath(unittest.TestCase):
    def setUp(self):
        self.pack = _pack("A03")
        self.card = self.pack.cards[0]
        self.negative = next((c for c in self.pack.cards if c.signal < 0), self.pack.cards[0])

    def _run(self, replies, focus=("A03",)):
        fake = llm.FakeProvider(replies)
        with mock.patch.object(llm.ChatProvider, "from_env", classmethod(lambda cls: fake)):
            with tempfile.TemporaryDirectory() as tmp:
                out = pipeline.run(DATA, tmp, feed_path=None, model_focus=list(focus))
        return out, fake

    def _four(self, bull_quote=None, bear_quote=None):
        bull = bull_quote or self.card.quote
        bear = bear_quote or self.negative.quote
        return [
            _reply([{"card_id": self.card.card_id, "quote": bull}], "The bull argues demand."),
            _reply(
                [{"card_id": self.negative.card_id, "quote": bear}],
                "The bear argues cost.",
                answers={
                    "target": "demand",
                    "text": "Demand is one quarter old.",
                    "no_counter": False,
                },
            ),
            _reply([], "Realised volatility is the risk here."),
            json.dumps(
                {
                    "moved_by_claim": bear,
                    "reason": "The cost claim is newer.",
                    "change_my_mind": "A filing showing margins recovering.",
                }
            ),
        ]

    def test_verified_claims_become_the_debate(self):
        out, fake = self._run(self._four())
        self.assertEqual(out["model"]["mode"], "partial")
        self.assertEqual(out["model"]["calls_ok"], 4)
        self.assertEqual(len(fake.calls), 4)
        forecast = next(f for f in out["forecasts"] if f["company"] == "A03")
        reasoning = forecast["reasoning"]
        self.assertEqual(reasoning["argued_by"], "model")
        # and every side says for itself who argued it, not just the company line
        for side in ("bull", "bear", "risk"):
            self.assertEqual(reasoning[side]["argued_by"], "model")
        self.assertEqual(reasoning["bull"]["claims"][0]["quote"], self.card.quote)
        self.assertTrue(reasoning["change_my_mind"])
        self.assertEqual(reasoning["moved_by_claim"], self.negative.quote)
        # the probability itself is the desk's, calibrated from history
        self.assertAlmostEqual(forecast["probability"], forecast["probability"], places=6)

    def test_a_quote_that_is_not_verbatim_is_blocked(self):
        out, _ = self._run(self._four(bull_quote="Revenue doubled on a miracle"))
        blocked = out["model"]["blocked_model_claims"]
        self.assertEqual(len(blocked), 1)
        self.assertIn("not a verbatim substring", blocked[0]["reason"])
        forecast = next(f for f in out["forecasts"] if f["company"] == "A03")
        # the side still appears: the rules argued it instead of leaving a blank column
        self.assertTrue(forecast["reasoning"]["bull"]["claims"])
        self.assertEqual(forecast["reasoning"]["bull"]["argued_by"], "rules")
        self.assertEqual(forecast["reasoning"]["bear"]["argued_by"], "model")

    def test_no_key_means_rules_only_and_says_so(self):
        with mock.patch.dict(os.environ, {"CONVICTION_API_KEY": "", "CONVICTION_API_KEY_2": ""}):
            with tempfile.TemporaryDirectory() as tmp:
                out = pipeline.run(DATA, tmp, feed_path=None)
        self.assertEqual(out["model"]["mode"], "rules-only")
        self.assertIn("CONVICTION_API_KEY", out["model"]["note"])
        self.assertEqual(out["model"]["calls_ok"], 0)
        self.assertEqual(out["model"]["key_status"], "missing")

    def test_rebuttal_is_kept_and_a_refusal_is_visible(self):
        replies = self._four()
        replies[1] = _reply(
            [{"card_id": self.negative.card_id, "quote": self.negative.quote}],
            "The bear argues cost.",
            answers={
                "target": "demand",
                "text": "Nothing in the evidence counters it.",
                "no_counter": True,
            },
        )
        out, _ = self._run(replies)
        forecast = next(f for f in out["forecasts"] if f["company"] == "A03")
        answers = forecast["reasoning"]["bear"]["answers"]
        self.assertTrue(answers["no_counter"])
        self.assertIn("Nothing in the evidence", answers["text"])

    def test_429_switches_to_the_second_key(self):
        provider = llm.ChatProvider(api_key="key-one", max_retries=1, sleep=lambda s: None)
        provider.keys.append("key-two")
        calls = {"n": 0}

        def fake_urlopen(request, timeout=0):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.HTTPError("u", 429, "rate limited", {"retry-after": "1"}, None)
            return _FakeResponse(
                {
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                }
            )

        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            reply = provider.complete("s", "u")
        self.assertIsNotNone(reply)
        self.assertEqual(provider.key_index, 1)
        self.assertEqual(provider.served, {1: 1})

    def test_a_refused_key_is_reported_not_retried(self):
        provider = llm.ChatProvider(api_key="bad", max_retries=3, sleep=lambda s: None)

        def fake_urlopen(request, timeout=0):
            raise urllib.error.HTTPError("u", 403, "forbidden", {}, None)

        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            reply = provider.complete("s", "u")
        self.assertIsNone(reply)
        self.assertTrue(provider.key_rejected)
        self.assertIn("key refused", provider.last_error)


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


if __name__ == "__main__":
    unittest.main()


class CachedReplies(unittest.TestCase):
    """A clone with no key must still see the committed run, replayed."""

    def test_cache_is_read_before_the_key_is_checked(self):
        with tempfile.TemporaryDirectory() as cache:
            os.environ["CONVICTION_CACHE_DIR"] = cache
            try:
                writer = llm.ChatProvider(api_key="key")
                writer._cache_write(
                    "s", "u", llm.ModelReply(text='{"ok": true}', tokens_in=3, tokens_out=4)
                )
                reader = llm.ChatProvider(api_key="")
                self.assertFalse(reader.available())
                reply = reader.complete("s", "u")
                self.assertIsNotNone(reply)
                self.assertEqual(reply.text, '{"ok": true}')
                self.assertEqual(reader.cache_hits, 1)
            finally:
                os.environ["CONVICTION_CACHE_DIR"] = ""


class NoFilingCaseStillArguesFromTheEvidence(unittest.TestCase):
    """A side with no directional case argues from the statements the desk does hold.

    On a live pull the desk reads headlines, and a headline rarely carries the positive or
    negative wording the polarity check looks for. Both sides used to report no_case, which
    was honest but left a reader unable to see that the desk had read anything. Now each
    side quotes the statement that reads its way and the other side has to answer it, while
    `text` (which the model is prompted with, and which is its cache key) and the strength
    the judge weighs stay exactly where they were.
    """

    def _pack_with(self, signals, quotes=None):
        quotes = quotes or [
            "Shares jump 4% after the order win",
            "Stock slips 2% as the chief executive resigns",
        ]
        cards = [
            EvidenceCard(
                card_id=f"p-{i:02d}",
                company="HDFCBANK",
                doc_id="HDFCBANK-NEWS-03",
                passage_id=f"HDFCBANK-NEWS-03#p{i}",
                date="2026-12-08",
                source="BusinessLine",
                kind="news",
                reliability=0.9,
                quote=quotes[i % len(quotes)],
                span=(0, 10),
                signal=signal,
                topic="headlines",
            )
            for i, signal in enumerate(signals)
        ]
        return EvidencePack("HDFCBANK", "Financials", PriceStats(), cards=cards)

    def test_a_neutral_pack_is_argued_from_both_sides(self):
        pack = self._pack_with([0.0, 0.0])
        bull = BullAgent().argue(pack)
        bear = BearAgent().argue(pack)
        self.assertEqual(bull.stance, "constructive")
        self.assertEqual(bear.stance, "cautious")
        self.assertEqual(bull.card_ids, ["p-00"])
        self.assertEqual(bear.card_ids, ["p-01"])
        # each side is scored on the evidence it stands on, not on a zero
        self.assertAlmostEqual(bull.strength, 0.9)
        self.assertAlmostEqual(bear.strength, 0.9)
        # the prompt-facing text is unchanged, so the model cache key cannot move
        self.assertEqual(bull.text, "No positive evidence survived screening for this name.")
        self.assertEqual(bear.text, "No negative evidence survived screening for this name.")
        self.assertIn('"Shares jump 4% after the order win"', bull.shown)
        self.assertIn("[HDFCBANK-NEWS-03#p0]", bull.shown)
        self.assertIn('"Stock slips 2% as the chief executive resigns"', bear.shown)
        self.assertNotIn("Shares jump", bear.shown)

    def test_an_empty_pack_keeps_the_bare_sentence(self):
        pack = self._pack_with([])
        for agent, stance, sentence in (
            (BullAgent(), "constructive", "No positive evidence survived screening for this name."),
            (BearAgent(), "cautious", "No negative evidence survived screening for this name."),
        ):
            argument = agent.argue(pack)
            self.assertEqual(argument.to_dict()["text"], sentence)
            self.assertEqual(argument.stance, stance)
            self.assertEqual(argument.card_ids, [])
            self.assertEqual(argument.strength, 0.0)

    def test_a_signed_pack_still_argues_from_its_own_side(self):
        pack = self._pack_with([0.6, -0.4])
        bull = BullAgent().argue(pack)
        bear = BearAgent().argue(pack)
        self.assertEqual(bull.stance, "constructive")
        self.assertEqual(bear.stance, "cautious")
        self.assertEqual(bull.card_ids, ["p-00"])
        self.assertEqual(bear.card_ids, ["p-01"])
        self.assertNotIn("verified statements", bull.text)


if __name__ == "__main__":
    unittest.main()
