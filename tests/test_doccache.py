"""The per-document cache answers exactly what computing would answer, or nothing at all."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction import doccache, pipeline

SHIPPED = os.path.join(os.path.dirname(doccache.HERE), "data", "cache", "doc_signals.json")


class Equivalence(unittest.TestCase):
    """A cached run and a computed run give the same numbers, and a bad file is never used."""

    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "doc_signals.json")
        doccache.DEFAULT_PATH = self.path
        doccache._STORE = None
        doccache._STATUS = "missing"
        doccache.reset()

    def tearDown(self):
        doccache.DEFAULT_PATH = SHIPPED
        doccache._STORE = None
        doccache._STATUS = "missing"
        doccache.reset()

    def test_a_cached_run_answers_exactly_what_a_computed_run_answers(self):
        computed_run = pipeline.run("data/stub", tempfile.mkdtemp())
        computed = {f["company"]: f["probability"] for f in computed_run["forecasts"]}
        self.assertTrue(computed, "the stub run should price at least one name")
        doccache.save(self.path)  # what that run remembered, as the freeze step writes it
        doccache._STORE = None
        doccache._STATUS = "missing"
        doccache.reset()
        cached_run = pipeline.run("data/stub", tempfile.mkdtemp())
        report = doccache.report()
        self.assertEqual(report["status"], "loaded")
        self.assertGreater(report["hits"], 0)
        self.assertEqual(report["misses"], 0, "a cached run should not compute anything")
        self.assertEqual(report["read"], "cached")
        cached = {f["company"]: f["probability"] for f in cached_run["forecasts"]}
        self.assertEqual(cached, computed)

    def test_a_file_from_other_code_is_ignored_whole(self):
        doccache.save(self.path)
        with open(self.path, encoding="utf-8") as fh:
            data = json.load(fh)
        data["signature"] = "some other scoring code"
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        doccache._STORE = None
        self.assertEqual(doccache.load(), "stale")
        self.assertEqual(doccache.store()["passages"], {})
        self.assertEqual(doccache.report()["read"], "computed")

    def test_a_corrupt_file_means_compute(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        doccache._STORE = None
        self.assertEqual(doccache.load(), "unreadable")
        self.assertEqual(doccache.store()["documents"], {})

    def test_a_missing_file_means_compute(self):
        doccache._STORE = None
        self.assertEqual(doccache.load(), "missing")
        self.assertEqual(doccache.report()["status"], "missing")
        self.assertEqual(doccache.report()["read"], "computed")

    def test_a_document_that_changed_is_computed_not_answered_from_the_file(self):
        doccache.store()["passages"]["0000"] = [1.0]
        pols = doccache.polarities("nothing in the file is this text")
        self.assertEqual(doccache.report()["misses"], 1)
        self.assertIsInstance(pols, list)
        self.assertEqual(len(doccache.store()["passages"]), 2, "the new passage is remembered")


if __name__ == "__main__":
    unittest.main()
