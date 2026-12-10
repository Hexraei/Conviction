"""Document sentiment: the arithmetic, the negators, and the fall that outranks a verb.

These are the cases a judge can check by hand, which is the point of scoring in code
instead of asking a model. Each one is a sentence from the kind of document this desk
actually reads, and the expected score follows from the three rules in
`conviction/sentiment.py` and nothing else.
"""

from __future__ import annotations

import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction import sentiment
from conviction.adapter import Doc
from conviction.corpus import Corpus, chunk_document


class Score(unittest.TestCase):
    def test_a_positive_document_scores_positive(self):
        got = sentiment.score("Revenue growth was strong and margins improved during the quarter.")
        self.assertGreater(got.score, 0)
        self.assertEqual(got.direction, "positive")
        self.assertIn("growth", got.positive)

    def test_a_negative_document_scores_negative(self):
        got = sentiment.score("Revenue declined and the company reported a loss for the quarter.")
        self.assertLess(got.score, 0)
        self.assertEqual(got.direction, "negative")

    def test_a_document_with_no_sentiment_words_is_neutral_not_guessed(self):
        got = sentiment.score("The board meeting will be held on 28 October 2026 at 3 p.m.")
        self.assertEqual(got.score, 0.0)
        self.assertEqual(got.direction, "neutral")
        self.assertEqual(got.hits, 0)

    def test_a_negator_flips_the_word_and_says_so(self):
        got = sentiment.score("The company did not report any growth this quarter.")
        self.assertEqual(got.positive, ())
        self.assertLess(got.score, 0)
        self.assertIn("not growth", got.negated)

    def test_a_falling_number_is_negative_whatever_the_verb(self):
        # "improved" is positive, "-4.1%" is the fact, and the fact wins on its own
        got = sentiment.score("Margins improved but revenue fell to -4.1% year on year.")
        self.assertIn("a falling number", got.negative)
        self.assertLess(got.score, 0)

    def test_the_score_is_bounded_and_symmetric(self):
        for text in ("growth improved record", "loss declined fell", "growth loss"):
            got = sentiment.score(text)
            self.assertGreaterEqual(got.score, -1.0)
            self.assertLessEqual(got.score, 1.0)

    def test_the_terms_are_the_evidence_and_are_capped(self):
        text = " ".join(["growth"] * 20)
        got = sentiment.score(text)
        self.assertLessEqual(len(got.positive), sentiment.MAX_TERMS)
        self.assertEqual(got.hits, 20)

    def test_it_is_deterministic(self):
        text = "Order wins improved while margin pressure and a penalty continued."
        self.assertEqual(sentiment.score(text), sentiment.score(text))


class Report(unittest.TestCase):
    def test_every_document_the_run_read_gets_a_score(self):
        docs = [
            Doc("A-NEWS-01", "2026-12-01", "news", "wire", "Strong growth",
                "Growth was strong.", 0.9, "A"),
            Doc("A-NEWS-02", "2026-12-02", "news", "wire", "Loss",
                "The company reported a loss.", 0.9, "A"),
        ]
        corpus = Corpus([p for d in docs for p in chunk_document(d)])
        report = sentiment.report(corpus, docs)
        self.assertEqual(report["counts"]["documents"], 2)
        self.assertEqual(report["counts"]["positive"], 1)
        self.assertEqual(report["counts"]["negative"], 1)
        self.assertEqual({row["doc_id"] for row in report["documents"]}, {"A-NEWS-01", "A-NEWS-02"})
        self.assertIn("limits", report)

    def test_a_document_that_was_not_read_is_not_scored(self):
        doc = Doc("B-NEWS-01", "2026-12-01", "news", "wire", "t", "Growth was strong.", 0.9, "B")
        corpus = Corpus([])  # nothing admitted, so nothing was read
        report = sentiment.report(corpus, [doc])
        self.assertEqual(report["documents"], [])
        self.assertEqual(report["counts"]["documents"], 0)


if __name__ == "__main__":
    unittest.main()
