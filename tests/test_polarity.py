"""The polarity rule is a fixed word list, so it can be pinned down exactly.

These tests are the rule table in executable form: if a word moves between the lists or
the numeric rule changes, one of them fails and the change has to be argued for.
"""

from __future__ import annotations

import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction.agents import _polarity
from conviction.manipulation import NEGATIVE_WORDS, POSITIVE_WORDS

BULLISH = "Revenue from operations for the quarter grew 30.9% year on year to 4988 crore."
BEARISH_WORDS = "Operating margin contracted 11 bps to 17.1%, pressured by input cost inflation."
BEARISH_NUMBER = "Revenue grew -0.8% year on year to 8886 crore."
NEUTRAL = "The company published its quarterly results."


class PolarityRule(unittest.TestCase):
    def test_growth_sentence_is_positive(self):
        self.assertGreater(_polarity(BULLISH), 0)

    def test_decline_words_are_negative(self):
        self.assertLess(_polarity(BEARISH_WORDS), 0)

    def test_a_negative_percentage_decides_on_its_own(self):
        self.assertEqual(_polarity(BEARISH_NUMBER), -1.0)

    def test_a_sentence_without_direction_words_is_neutral(self):
        self.assertEqual(_polarity(NEUTRAL), 0.0)

    def test_topic_nouns_are_not_sentiment(self):
        for noun in ("margin", "order", "orders", "demand", "capacity", "guidance"):
            self.assertNotIn(
                noun,
                POSITIVE_WORDS,
                f"{noun} is a topic, not a direction: 'margin contracted' would read as good news",
            )

    def test_decline_vocabulary_is_present(self):
        for word in ("contracted", "pressured", "compressed", "slowed", "eroded", "headwind"):
            self.assertIn(word, NEGATIVE_WORDS)

    def test_the_rule_is_deterministic(self):
        self.assertEqual(_polarity(BEARISH_WORDS), _polarity(BEARISH_WORDS))
        self.assertEqual(_polarity(BULLISH), 1.0)


if __name__ == "__main__":
    unittest.main()
