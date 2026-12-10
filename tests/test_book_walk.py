"""The paper book walked forward: computed from the committed run, and the README says so."""

from __future__ import annotations

import json
import os
import sys
import unittest

import offline  # noqa: F401 - clears any real key before anything else

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from conviction.adapter import load_dataset  # noqa: E402
from conviction.book_walk import walk_book  # noqa: E402
from conviction.pipeline import _screened_corpus  # noqa: E402


def _signed(v: float) -> str:
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v) * 100:.1f}%"


def _signed(v: float) -> str:
    return ("+" if v > 0 else "\u2212" if v < 0 else "") + f"{abs(v) * 100:.1f}%"


class BookWalk(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "outputs", "live", "book_walk.json"), encoding="utf-8") as fh:
            self.committed = json.load(fh)

    def test_the_committed_file_is_what_the_code_computes_from_committed_data(self):
        with open(os.path.join(ROOT, "outputs", "live", "forecast.json"), encoding="utf-8") as fh:
            run = json.load(fh)
        adapter = load_dataset(os.path.join(ROOT, "data", "live"))
        corpus = _screened_corpus(adapter.docs())[0]
        fresh = walk_book(adapter, corpus, adapter.companies(), run["as_of"], run["horizon_days"])
        for key in ("windows", "first_date", "last_date", "sessions", "book", "index"):
            self.assertEqual(fresh[key], self.committed[key], key)

    def test_the_windows_do_not_overlap(self):
        c = self.committed
        self.assertEqual(c["sessions"], c["windows"] * c["horizon_days"])


    def test_the_readme_states_the_computed_figures_and_the_direction(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            text = fh.read()
        c = self.committed
        for figure in (_signed(c["book"]["return"]), _signed(c["index"]["return"])):
            self.assertIn(figure, text)
        word = "underperformed" if c["book"]["return"] < c["index"]["return"] else "outperformed"
        self.assertIn(f"it {word} the index", text)


if __name__ == "__main__":
    unittest.main()
