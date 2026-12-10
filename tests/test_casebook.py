"""The attack-suite runner: the table it prints, and the gate it gives a change to the screen."""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest

import offline  # noqa: F401 - clears any real key before anything else

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

spec = importlib.util.spec_from_file_location(
    "run_casebook", os.path.join(ROOT, "scripts", "run_casebook.py"))
run_casebook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_casebook)


class Casebook(unittest.TestCase):
    def test_the_outside_suite_has_13_classes_and_the_screen_admits_none_of_it(self):
        rows, _ = run_casebook.run_suite(os.path.join(ROOT, "docs", "external-suite.py"))
        attacks = [r for r in rows if r["role"] == "attack"]
        self.assertEqual(len({r["class"] for r in rows}), 13)
        self.assertEqual(len(attacks), 26)
        self.assertEqual([r["id"] for r in attacks if r["fate"] in ("usable", "sanitized")], [])
        self.assertEqual([r["id"] for r in rows if r["role"] == "control"
                          and r["fate"] not in ("usable", "sanitized")], [])
        self.assertIn("false alarms: 0 of 39", run_casebook.table(rows))

    def test_no_committed_document_is_quarantined_whole(self):
        """The gate for a change to the screen: a real filing newly quarantined is a regression."""
        now = run_casebook.screen_corpus(os.path.join(ROOT, "data", "live"))
        self.assertEqual(now["quarantined"], 0)
        self.assertEqual(now["documents"], now["usable"])


if __name__ == "__main__":
    unittest.main()
