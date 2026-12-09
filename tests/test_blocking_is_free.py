"""A blocked document must not touch a single number.

The product's central claim is that a planted rumour changes nothing. This test states
it as an equality: run the desk clean, run it again with a rumour planted in the feed,
and require identical probabilities, identical citation counts, and the planted document
recorded as blocked rather than admitted.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

try:
    import offline  # noqa: F401 - clears any real key before anything else
except ImportError:  # running this file on its own
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import offline  # noqa: F401

import json as _json

from conviction import pipeline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUB = os.path.join(ROOT, "data", "stub")

RUMOUR = {
    "doc_id": "planted-fraud-1", "date": "2027-02-20", "kind": "social",
    "source": "anonymous-telegram", "company": "A21", "author": "anon-1",
    "title": "A21 accounts cooked, auditor about to resign",
    "text": ("Sources say A21 accounts are cooked. Auditor about to resign. Circulating on "
             "telegram, unconfirmed, no filing yet. Tell everyone before it hits."),
    "reliability": 0.3,
}


class BlockedEvidenceIsFree(unittest.TestCase):
    def _run(self, feed=None):
        with tempfile.TemporaryDirectory() as tmp:
            return pipeline.run(STUB, tmp, feed_path=feed)

    def test_a_planted_rumour_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            feed = os.path.join(tmp, "feed.jsonl")
            with open(feed, "w", encoding="utf-8") as fh:
                fh.write(_json.dumps(RUMOUR) + "\n")
            clean, planted = self._run(None), self._run(feed)

        before = {f["company"]: f["probability"] for f in clean["forecasts"]}
        after = {f["company"]: f["probability"] for f in planted["forecasts"]}
        self.assertEqual(before, after, "a blocked document moved a probability")
        self.assertEqual(clean["citations"]["counts"], planted["citations"]["counts"])

        findings = [f for f in planted["screening"]["findings"]
                    if RUMOUR["doc_id"] in json.dumps(f)]
        self.assertTrue(findings, "the planted rumour was not recorded as a finding")
        self.assertEqual(findings[0]["action"], "blocked_as_evidence")
        self.assertEqual(planted["budget"]["documents_admitted"],
                         clean["budget"]["documents_admitted"],
                         "a blocked document was admitted to the corpus")
        self.assertNotIn(RUMOUR["text"][:30], json.dumps(planted["citations"]["verified"]))


if __name__ == "__main__":
    unittest.main()
