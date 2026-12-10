"""Stored judge runs: a press is stored, an identical press is reused, a stored run replays."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

import offline  # noqa: F401 - clears any real key before anything else

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from conviction import runs  # noqa: E402

ITEM = {
    "kind": "news",
    "company": "A07",
    "source": "runs-test",
    "reliability": 0.8,
    "title": "order win",
    "text": "A07 said it won an order worth 900 crore with execution starting next quarter.",
}


class StoredRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.feed = os.path.join(self.tmp, "feed.jsonl")
        open(self.feed, "w").close()

    def press(self):
        return runs.run_item(dict(ITEM), "data/stub", self.feed, self.tmp, None, None)

    def test_a_second_identical_press_reuses_the_stored_run_and_says_so(self):
        status, first = self.press()
        self.assertTrue(status.startswith("200"), first)
        self.assertFalse(first["reused"])
        status, second = self.press()
        self.assertTrue(second["reused"])
        self.assertIn("model was not called again", second["reused_note"])
        self.assertEqual(second["run_id"], first["run_id"])

    def test_without_a_key_the_press_says_so_and_is_still_stored(self):
        _, body = self.press()
        self.assertFalse(body["live"]["model_called"])
        self.assertIn("No model answered", body["live"]["note"])
        stored = runs.get(self.tmp, body["run_id"])
        self.assertEqual(stored["item"]["company"], "A07")
        self.assertIsNone(stored["model"])
        self.assertEqual(stored["tokens_in"], 0)

    def test_a_stored_run_replays_identically_with_no_key(self):
        _, body = self.press()
        a = runs.get(self.tmp, body["run_id"])["body"]
        b = runs.get(self.tmp, body["run_id"])["body"]
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(json.dumps(a["debate"], sort_keys=True),
                         json.dumps(body["debate"], sort_keys=True))
        self.assertEqual([r["run_id"] for r in runs.listing(self.tmp)], [body["run_id"]])

    def test_a_run_id_cannot_name_another_file(self):
        self.assertIsNone(runs.get(self.tmp, "../../etc/passwd"))

    def test_other_feed_items_do_not_change_the_key(self):
        _, one = self.press()
        with open(self.feed, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(ITEM, title="something else", text="A03 moved.")) + "\n")
        _, two = self.press()
        self.assertTrue(two["reused"])
        self.assertEqual(one["run_id"], two["run_id"])

    def test_a_different_item_is_a_different_run(self):
        _, one = self.press()
        other = dict(ITEM, title="order loss", text="A07 said it lost an order worth 400 crore.")
        _, two = runs.run_item(other, "data/stub", self.feed, self.tmp, None, None)
        self.assertNotEqual(one["run_id"], two["run_id"])


if __name__ == "__main__":
    unittest.main()
