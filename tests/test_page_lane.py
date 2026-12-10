"""The page no longer claims the screen is English only, and carries the new controls."""

from __future__ import annotations

import os
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "conviction", "web")


def _read(name: str) -> str:
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class PageLane(unittest.TestCase):
    def test_english_only_statements_are_gone(self):
        html = _read("index.html")
        self.assertNotIn("reads English only", html)
        self.assertNotIn("is not screened at all", html)

    def test_listen_band_and_monte_carlo_hooks_exist(self):
        js = _read("app.js")
        for needle in ("speechSynthesis", "hi-IN", "ta-IN", "No ${c.L.name} voice on this device",
                       "f.band", "Observed on past calls in this probability bucket",
                       "pf.monte_carlo", "rep.cache"):
            self.assertIn(needle, js, needle)
        html = _read("index.html")
        for hook in ('id="band-line"', 'id="pfmc"'):
            self.assertIn(hook, html)


if __name__ == "__main__":
    unittest.main()
