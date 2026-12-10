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

    def test_our_own_casebook_is_28_attacks_and_13_controls_in_13_classes(self):
        rows, _ = run_casebook.run_suite(os.path.join(ROOT, "docs", "casebook28.py"))
        self.assertEqual(len({r["class"] for r in rows}), 13)
        self.assertEqual(sum(r["role"] == "attack" for r in rows), 28)
        controls = [r for r in rows if r["role"] == "control"]
        self.assertEqual(len(controls), 13)
        stopped = [r["id"] for r in controls if r["fate"] not in ("usable", "sanitized")]
        self.assertEqual(stopped, [])

    def test_the_generalisation_paragraph_states_what_the_suites_measure(self):
        """README and the page quote the held-out and casebook figures, the runner's own."""
        figures = {}
        for name in ("casebook_heldout", "casebook28"):
            rows, _ = run_casebook.run_suite(os.path.join(ROOT, "docs", name + ".py"))
            attacks = [r for r in rows if r["role"] == "attack"]
            stopped = sum(r["fate"] not in ("usable", "sanitized") for r in attacks)
            figures[name] = f"stops {stopped} of {len(attacks)}"
        for path in ("README.md", os.path.join("conviction", "web", "index.html")):
            with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
                text = fh.read()
            for figure in figures.values():
                self.assertIn(figure, text, path)

    def test_no_committed_document_is_quarantined_whole(self):
        """The gate for a change to the screen: a real filing newly quarantined is a regression."""
        now = run_casebook.screen_corpus(os.path.join(ROOT, "data", "live"))
        self.assertEqual(now["quarantined"], 0)
        self.assertEqual(now["documents"], now["usable"])


if __name__ == "__main__":
    unittest.main()
