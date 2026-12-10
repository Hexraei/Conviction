"""outputs/live/screen_suites.json equals a fresh run of each suite, and is never summed."""
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from build_screen_suites import SUITES, figures  # noqa: E402

FORBIDDEN = {"total", "combined", "overall", "sum"}


def _keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from _keys(v)


class ScreenSuites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.path.join(ROOT, "outputs", "live", "screen_suites.json")
        with open(path, encoding="utf-8") as fh:
            cls.doc = json.load(fh)

    def test_numbers_equal_a_fresh_run(self):
        by_id = {s["id"]: s for s in self.doc["suites"]}
        for sid, _title, path, *_ in SUITES:
            with self.subTest(suite=sid):
                fresh = figures(path)
                self.assertEqual({k: by_id[sid][k] for k in fresh}, fresh)

    def test_ids_distinct_and_no_total(self):
        ids = [s["id"] for s in self.doc["suites"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(FORBIDDEN & {k.lower() for k in _keys(self.doc)}, set())

    def test_readings(self):
        for s in self.doc["suites"]:
            self.assertIn(s["reading"], ("fit", "generalisation"))
        held = next(s for s in self.doc["suites"] if s["id"] == "heldout")
        self.assertEqual(held["reading"], "generalisation")


if __name__ == "__main__":
    unittest.main()
