"""The live path, tested against recorded payloads instead of the network.

`live.py` and `live_fetch.py` were the only modules with no tests, and they are the
ones that run on the day a judge presses the button. The fixtures in
`tests/fixtures/live/` are recorded responses from the two real endpoints: Yahoo's
chart API for five NIFTY names and the NIFTY 50 itself, and a Google News RSS result
trimmed to eight items. Nothing here touches the network: `_get` is replaced, so a
fetch that is attempted fails the test instead of reaching out.

What this pins, in the order the bugs were found:

* a recorded bundle parses, validates and runs the whole desk end to end;
* the cache directory can be pinned, so a bundle pulled before midnight IST is still
  the bundle a server reads after midnight;
* a live run produces verified claims, which needs the publisher names Google News
  actually prints to score as trusted and the headline fallback for companies whose
  news never matches the topic queries;
* a committed live run is served on a cold start instead of running the desk, and a
  stub run is not served under a live label.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import offline  # noqa: F401 - clears any real key before anything else

import wsgi
from conviction import explain, live, pipeline, report
from conviction.live_fetch import FIVE, UNIVERSE, _reliability, _rss_items

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "live"
FIVE_UNIVERSE = [row for row in UNIVERSE if row[0] in FIVE]
CALLS = {"network": 0, "allowed": True}


def _recorded_get(url: str, timeout: int = 25, retries: int = 2, deadline=None):
    """Stand in for the network: serve the recorded payload for this URL, or fail."""
    CALLS["network"] += 1
    if not CALLS["allowed"]:
        raise RuntimeError(f"the test forbade a network fetch: {url}")
    if "news.google.com" in url:
        return 200, (FIXTURES / "news_tcs.xml").read_bytes()
    if "corporate-announcements" in url:
        symbol = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["symbol"][0]
        path = FIXTURES / f"announcements_{symbol}.json"
        if not path.exists():
            raise RuntimeError(f"no recording for {url}")
        return 200, path.read_bytes()
    match = re.search(r"/chart/([^?]+)", url)
    if not match:
        raise RuntimeError(f"no recording for {url}")
    symbol = urllib.parse.unquote(match.group(1))
    name = "INDEX" if symbol.startswith("^") else symbol.split(".")[0]
    path = FIXTURES / f"chart_{name}.json"
    if not path.exists():
        raise RuntimeError(f"no recording for {url}")
    return 200, path.read_bytes()


class RecordedBundle(unittest.TestCase):
    """One recorded pull, built once, then re-run with the network switched off."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="conviction-live-")
        cls.cache_root = os.path.join(cls.tmp, "cache")
        cls.out = os.path.join(cls.tmp, "out")
        cls.universe_patch = mock.patch.object(live, "UNIVERSE", FIVE_UNIVERSE)
        cls.get_patch = mock.patch.object(live, "_get", _recorded_get)
        # the adapter paces its price requests; a test should not wait out the pacing
        cls.sleep_patch = mock.patch.object(live.time, "sleep")
        cls.universe_patch.start()
        cls.get_patch.start()
        cls.sleep_patch.start()
        cls.addClassCleanup(cls.sleep_patch.stop)
        cls.addClassCleanup(cls.get_patch.stop)
        cls.addClassCleanup(cls.universe_patch.stop)

        cls.adapter = live.LiveAdapter(cache_root=cls.cache_root)
        cls.adapter.validate()
        cls.cache_dir = cls.adapter._dir
        cls.docs = cls.adapter.docs()

        # from here on, any fetch is a test failure rather than a recording
        CALLS["allowed"] = False
        cls.env_patch = mock.patch.dict(os.environ, {live.DIR_ENV: cls.cache_dir})
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        CALLS["network"] = 0
        cls.outputs = pipeline.run("live", cls.out, use_model=False)
        report.write(cls.outputs, cls.out)

    @classmethod
    def tearDownClass(cls):
        CALLS["allowed"] = True

    def test_the_bundle_parses_and_validates(self):
        self.assertEqual(self.adapter.companies(), list(FIVE))
        self.assertEqual(self.adapter.manifest()["name"], "live-nse")
        self.assertGreaterEqual(len(self.adapter.index()), 65)
        for symbol in FIVE:
            self.assertGreaterEqual(len(self.adapter.prices(symbol)), 65, symbol)
        self.assertTrue(any(d.kind == "news" for d in self.docs))
        self.assertTrue(any(d.kind == "macro" for d in self.docs))
        filings = [d for d in self.docs if d.kind == "filing"]
        self.assertTrue(filings, "the announcements endpoint produced no filing documents")
        for doc in filings:
            self.assertEqual(doc.company, doc.doc_id.split("-")[0])
            self.assertTrue(doc.url.startswith("https://nsearchives.nseindia.in/"), doc.url)
            self.assertEqual(doc.reliability, 0.95)

    def test_every_expected_file_is_in_the_cache_with_its_url(self):
        names = self.adapter._expected_files()
        self.assertEqual(len(names), 5 + 1 + 5 + 3 + 5)
        for name in names:
            path = os.path.join(self.cache_dir, name)
            self.assertTrue(os.path.exists(path), name)
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertTrue(payload.get("url"), name)
            self.assertTrue(payload.get("fetched_at"), name)
        meta = json.loads(Path(self.cache_dir, "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(len(meta["sources"]), len(names))
        self.assertTrue(meta["fetched_at"])
        self.assertIn("terms", meta)

    def test_the_whole_desk_runs_from_the_bundle_with_the_network_dead(self):
        self.assertEqual(CALLS["network"], 0, "the run fetched instead of reading the cache")
        self.assertEqual(len(self.outputs["forecasts"]), 5)
        self.assertEqual(self.outputs["dataset"]["manifest"]["name"], "live-nse")
        self.assertTrue(os.path.exists(os.path.join(self.out, "run_meta.json")))

    def test_a_live_run_produces_verified_claims_and_blocks_none(self):
        counts = self.outputs["citations"]["counts"]
        self.assertGreater(counts["verified"], 0, "a live run that cites nothing is a broken run")
        self.assertEqual(counts["blocked"], 0)

    def test_a_claim_quotes_a_headline_that_is_in_the_bundle(self):
        claim = self.outputs["citations"]["verified"][0]
        self.assertTrue(claim["source_url"] or claim["doc_id"])
        self.assertTrue(claim["quote"].strip())

    def test_a_committed_live_run_is_served_on_a_cold_start(self):
        with mock.patch.object(wsgi, "DATASET", "live"), mock.patch.object(
            wsgi, "REPO_OUTPUTS", self.out
        ):
            committed = wsgi._committed()
        self.assertIsNotNone(committed)
        self.assertEqual(len(committed["forecasts"]), 5)

    def test_a_stub_run_is_not_served_under_a_live_label(self):
        stub_out = os.path.join(self.tmp, "stub-out")
        report.write(pipeline.run("data/stub", stub_out, use_model=False), stub_out)
        with mock.patch.object(wsgi, "DATASET", "live"), mock.patch.object(
            wsgi, "REPO_OUTPUTS", stub_out
        ):
            self.assertIsNone(wsgi._committed())
        with mock.patch.object(wsgi, "DATASET", os.path.abspath("data/stub")), mock.patch.object(
            wsgi, "REPO_OUTPUTS", stub_out
        ):
            self.assertIsNotNone(wsgi._committed())

    def test_the_plain_english_page_tells_the_truth_about_live_data(self):
        text = explain.build(self.outputs)["explain_md"]
        self.assertNotIn("anonymised on purpose", text)
        self.assertNotIn("No external market data was used", text)
        self.assertIn("Yahoo Finance", text)
        self.assertIn("Google News RSS", text)
        self.assertIn("Nothing is anonymised", text)

    def test_the_same_page_still_says_the_stub_is_anonymised(self):
        stub = pipeline.run("data/stub", os.path.join(self.tmp, "stub-explain"), use_model=False)
        text = explain.build(stub)["explain_md"]
        self.assertIn("anonymised on purpose", text)
        self.assertIn("No external market data was used", text)
        self.assertNotIn("Nothing is anonymised", text)

    def test_the_benchmark_is_named_the_way_the_data_is(self):
        self.assertTrue(
            all("NIFTY 50" in f["event"] for f in self.outputs["forecasts"]),
            self.outputs["forecasts"][0]["event"],
        )

    def test_inspect_reports_a_filing_coverage_line_for_a_live_bundle(self):
        report = self.adapter.report()
        self.assertEqual(report["filing_coverage"], f"{len(FIVE)}/{len(FIVE)}")


class CacheDirectory(unittest.TestCase):
    """Where a bundle is written, and how a run finds it again after midnight."""

    def test_a_run_before_midnight_is_still_found_after_midnight(self):
        root = tempfile.mkdtemp(prefix="conviction-cache-")
        env = {live.CACHE_ENV: root, live.DIR_ENV: ""}
        with mock.patch.dict(os.environ, env), mock.patch.object(
            live, "_today_ist", return_value="2026-12-09"
        ):
            before = live.LiveAdapter(cache_root=root)._dir
        self.assertTrue(before.endswith(os.path.join("", "2026-12-09")))
        Path(before, "meta.json").write_text("{}", encoding="utf-8")
        env = {live.CACHE_ENV: root, live.DIR_ENV: before}
        with mock.patch.dict(os.environ, env), mock.patch.object(
            live, "_today_ist", return_value="2026-12-10"
        ):
            after = live.LiveAdapter(cache_root=root)._dir
        self.assertEqual(before, after, "the pinned directory must not follow the clock")

    def test_the_dated_bundle_can_be_named_without_moving_the_root(self):
        root = tempfile.mkdtemp(prefix="conviction-cache-")
        with mock.patch.dict(
            os.environ, {live.CACHE_ENV: root, live.DIR_ENV: "", live.DATE_ENV: "2026-12-09"}
        ), mock.patch.object(live, "_today_ist", return_value="2026-12-10"):
            resolved = live.LiveAdapter(cache_root=root)._dir
        self.assertEqual(resolved, os.path.join(root, "2026-12-09"))

    def test_the_root_can_be_overridden_by_the_environment(self):
        root = tempfile.mkdtemp(prefix="conviction-cache-")
        with mock.patch.dict(
            os.environ, {live.CACHE_ENV: root, live.DIR_ENV: "", live.DATE_ENV: ""}
        ), mock.patch.object(live, "_today_ist", return_value="2026-12-09"):
            self.assertEqual(live.cache_root_default(), root)
            self.assertEqual(live.LiveAdapter()._dir, os.path.join(root, "2026-12-09"))

    def test_the_default_is_the_documented_path(self):
        with mock.patch.dict(
            os.environ, {live.CACHE_ENV: "", live.DIR_ENV: "", live.DATE_ENV: ""}
        ), mock.patch.object(live, "_today_ist", return_value="2026-12-09"):
            self.assertEqual(
                live.LiveAdapter()._dir, os.path.join("data", "cache", "live", "2026-12-09")
            )


class PublisherTrust(unittest.TestCase):
    """Google News prints publishers its own way; the trust list must still match."""

    def test_trusted_publishers_are_recognised_however_they_are_printed(self):
        for name in (
            "Moneycontrol.com",
            "BusinessLine",
            "CNBC TV18",
            "The Financial Express",
            "Reuters",
            "Livemint",
            "Business Standard",
            "NSE India",
            "The Economic Times",
        ):
            self.assertEqual(_reliability(name), 0.9, name)

    def test_mid_trust_and_unknown_publishers_still_differ(self):
        self.assertEqual(_reliability("Upstox"), 0.7)
        self.assertEqual(_reliability("NDTV Profit"), 0.7)
        self.assertEqual(_reliability("Kalkine India"), 0.45)
        self.assertEqual(_reliability(""), 0.45)


class HeadlineText(unittest.TestCase):
    """A quote has to be the sentence the publisher wrote, once."""

    def test_the_headline_is_not_quoted_twice(self):
        items = _rss_items((FIXTURES / "news_tcs.xml").read_bytes(), 8)
        self.assertTrue(items)
        for item in items:
            self.assertEqual(item["summary"], "", item["title"])
            self.assertNotIn("&nbsp;", item["title"])
            self.assertNotIn("&nbsp;", item["summary"])


def _freeze_module():
    """scripts/ is not a package, so load the freeze script by path."""
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "freeze_live_bundle.py"
    spec = importlib.util.spec_from_file_location("freeze_live_bundle", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FrozenBundle(unittest.TestCase):
    """A pull frozen into the repo's dataset format is what the page would serve."""

    @classmethod
    def setUpClass(cls):
        from conviction import serving
        from conviction.adapter import JsonDatasetAdapter

        cls.serving = serving
        cls.tmp = tempfile.mkdtemp(prefix="conviction-freeze-")
        cls.bundle = os.path.join(cls.tmp, "data", "live")
        cls.out = os.path.join(cls.tmp, "outputs", "live")
        patches = [
            mock.patch.object(live, "UNIVERSE", FIVE_UNIVERSE),
            mock.patch.object(live, "_get", _recorded_get),
            mock.patch.object(live.time, "sleep"),
        ]
        for patch in patches:
            patch.start()
            cls.addClassCleanup(patch.stop)
        adapter = live.LiveAdapter(cache_root=os.path.join(cls.tmp, "cache"))
        adapter.validate()
        cls.written = _freeze_module().write_bundle(adapter, Path(cls.bundle))
        cls.outputs = pipeline.run(cls.bundle, cls.out, use_model=False)
        report.write(cls.outputs, cls.out)
        cls.frozen = JsonDatasetAdapter(cls.bundle)
        cls.frozen.validate()

    def test_the_bundle_reads_back_as_a_live_dataset(self):
        self.assertEqual(self.written["companies"], len(FIVE))
        self.assertEqual(self.frozen.manifest()["name"], "live-nse")
        self.assertEqual(self.frozen.companies(), list(FIVE))
        self.assertGreaterEqual(len(self.frozen.prices("TCS")), 65)

    def test_the_documents_survive_the_freeze_with_their_provenance(self):
        news = [d for d in self.frozen.docs() if d.kind == "news"]
        self.assertTrue(news)
        self.assertTrue(all(d.url for d in news), "a frozen headline must keep its link")
        self.assertTrue(all(d.fetched_at for d in news))

    def test_the_sources_a_live_pull_does_not_have_are_empty_not_invented(self):
        social = os.path.join(self.bundle, "social.jsonl")
        self.assertTrue(os.path.exists(social))
        self.assertEqual(os.path.getsize(social), 0, "social.jsonl should be empty on a live pull")
        # filings are connected now, so the file must carry them and every one must be citable
        path = os.path.join(self.bundle, "filings.jsonl")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh if line.strip()]
        self.assertGreater(len(records), 0, "the live bundle carries no filing documents")
        for record in records:
            self.assertEqual(record["kind"], "filing")
            self.assertTrue(record["url"].startswith("https://nsearchives.nseindia.in/"), record)
            self.assertTrue(record["text"].strip())
            self.assertTrue(record["fetched_at"])

    def test_the_frozen_run_is_served_as_live_and_cites_its_sources(self):
        self.assertEqual(self.serving.committed_live(self.bundle, self.out), self.bundle)
        self.assertEqual(self.serving.ran_name(self.serving.run_meta(self.out)), "live-nse")
        counts = self.outputs["citations"]["counts"]
        self.assertGreater(counts["verified"], 0)
        self.assertEqual(counts["blocked"], 0)


class CommittedLiveBundle(unittest.TestCase):
    """Dropping a live bundle into the repo switches the page; half a bundle does not."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="conviction-bundle-")
        self.bundle = os.path.join(self.tmp, "data", "live")
        self.outputs = os.path.join(self.tmp, "outputs", "live")
        os.makedirs(self.bundle)
        os.makedirs(self.outputs)
        patches = [
            mock.patch.object(wsgi, "LIVE_BUNDLE", self.bundle),
            mock.patch.object(wsgi, "LIVE_OUTPUTS", self.outputs),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _write(self, path, payload):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)

    def _bundle(self, name="live-nse"):
        self._write(os.path.join(self.bundle, "manifest.json"), {"name": name})

    def _run(self, name="live-nse"):
        self._write(
            os.path.join(self.outputs, "run_meta.json"), {"dataset": {"manifest": {"name": name}}}
        )

    def test_a_complete_bundle_is_what_the_page_serves(self):
        self._bundle()
        self._run()
        self.assertEqual(wsgi._committed_live(), self.bundle)

    def test_a_bundle_without_its_outputs_falls_back_to_the_stub(self):
        self._bundle()
        self.assertEqual(wsgi._committed_live(), "")

    def test_outputs_without_a_bundle_fall_back_to_the_stub(self):
        self._run()
        self.assertEqual(wsgi._committed_live(), "")

    def test_a_stub_bundle_copied_into_the_live_slot_is_not_served_as_live(self):
        self._bundle(name="stub-market")
        self._run(name="stub-market")
        self.assertEqual(wsgi._committed_live(), "")

    def test_a_live_bundle_with_stub_outputs_is_not_served(self):
        self._bundle()
        self._run(name="stub-market")
        self.assertEqual(wsgi._committed_live(), "")

    def test_the_health_line_says_which_data_the_page_is_showing(self):
        self._bundle()
        self._run()
        with mock.patch.object(wsgi, "DATASET", self.bundle):
            health = wsgi._health()
        self.assertEqual(health["dataset"], "live")
        self.assertTrue(health["committed_live_bundle"])
        with mock.patch.object(wsgi, "DATASET", os.path.abspath("data/stub")):
            health = wsgi._health()
        self.assertEqual(health["dataset"], "committed stub")


if __name__ == "__main__":
    unittest.main(verbosity=2)
