"""The cached-answer action: read only, and labelled so it cannot pass for a live run."""

from __future__ import annotations

import os
import re
import unittest

import offline  # noqa: F401 - clears any real key before anything else

WEB = os.path.join(os.path.dirname(__file__), "..", "conviction", "web")


def _read(name: str) -> str:
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class CachedAnswer(unittest.TestCase):
    def test_the_form_offers_both_actions_and_the_cached_one_is_labelled(self):
        html = _read("index.html")
        self.assertIn(">Run it live<", html)
        self.assertIn(">Show the cached answer<", html)
        self.assertIn("Cached answer, not a new run", html)

    def test_showing_the_cached_answer_makes_no_request(self):
        js = _read("app.js")
        body = re.search(r"function showCached\(\) \{.*?\n\}\n", js, re.S).group(0)
        for call in ("fetch(", "XMLHttpRequest", "localStorage", "rememberRun"):
            self.assertNotIn(call, body)


if __name__ == "__main__":
    unittest.main()
