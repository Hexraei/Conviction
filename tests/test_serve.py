"""Serve the run that is committed, and nothing else.

The 12:51 drift on 10 December: the local server ran the desk at start-up, so restarting it
rewrote `outputs/live` and the page moved from HINDUNILVR 67.35% to 67.1% and from 57.4%
invested to 57.0%. These tests pin the rule that a restart cannot move a number.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

import offline  # noqa: F401 - clears any real key before anything else

import wsgi  # noqa: E402 - needs offline's env set first
from conviction import server  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUB_OUT = os.path.join(ROOT, "outputs")
LIVE_OUT = os.path.join(ROOT, "outputs", "live")
FEED = os.path.join(tempfile.mkdtemp(prefix="conviction-serve-"), "feed_extra.jsonl")


def _committed(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _never(*_args, **_kwargs):
    raise AssertionError("serve ran the desk")


class ServeNeverComputes(unittest.TestCase):
    def test_it_serves_the_committed_run_without_running_the_desk(self):
        with mock.patch("conviction.pipeline.run", side_effect=_never):
            state = server.committed("data/stub", STUB_OUT, FEED)
        committed = _committed(os.path.join(STUB_OUT, "forecast.json"))
        self.assertEqual(
            [f["probability"] for f in state["forecasts"]],
            [f["probability"] for f in committed["forecasts"]],
        )
        self.assertEqual(state["as_of"], committed["as_of"])

    def test_two_starts_serve_the_same_numbers(self):
        first = server.committed("data/stub", STUB_OUT, FEED)
        second = server.committed("data/stub", STUB_OUT, FEED)
        self.assertEqual(
            [(f["company"], f["probability"]) for f in first["forecasts"]],
            [(f["company"], f["probability"]) for f in second["forecasts"]],
        )

    def test_it_refuses_rather_than_computing_when_nothing_is_committed(self):
        empty = tempfile.mkdtemp(prefix="conviction-empty-")
        with mock.patch("conviction.pipeline.run", side_effect=_never):
            with self.assertRaises(SystemExit) as caught:
                server.committed("data/stub", empty, FEED)
        self.assertIn("never runs the desk", str(caught.exception))

    def test_a_committed_run_for_another_dataset_is_not_served(self):
        empty = tempfile.mkdtemp(prefix="conviction-other-")
        with open(os.path.join(empty, "run_meta.json"), "w", encoding="utf-8") as fh:
            json.dump({"as_of": "2027-02-26", "dataset": {"manifest": {"name": "live-nse"}}}, fh)
        with mock.patch("conviction.pipeline.run", side_effect=_never):
            with self.assertRaises(SystemExit):
                server.committed("data/stub", empty, FEED)


class CutoffIsPinned(unittest.TestCase):
    def test_configure_pins_the_committed_cutoff_when_none_is_given(self):
        wsgi.configure("data/stub", STUB_OUT, FEED)
        committed = _committed(os.path.join(STUB_OUT, "run_meta.json"))
        self.assertEqual(wsgi._CFG["as_of"], committed["as_of"])

    def test_an_explicit_cutoff_wins(self):
        wsgi.configure("data/stub", STUB_OUT, FEED, as_of="2030-01-01")
        self.assertEqual(wsgi._CFG["as_of"], "2030-01-01")


class LiveBundleIsServedFromDisk(unittest.TestCase):
    def test_the_committed_live_bundle_answers_without_a_pull(self):
        if not os.path.isfile(os.path.join(LIVE_OUT, "forecast.json")):
            self.skipTest("no committed live bundle in this checkout")
        with mock.patch("conviction.pipeline.run", side_effect=_never):
            state = server.committed("live", LIVE_OUT, FEED)
        committed = _committed(os.path.join(LIVE_OUT, "forecast.json"))
        self.assertEqual(state["as_of"], committed["as_of"])
        self.assertEqual(
            {f["company"]: f["probability"] for f in state["forecasts"]},
            {f["company"]: f["probability"] for f in committed["forecasts"]},
        )
