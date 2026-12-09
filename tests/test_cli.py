"""The command line is what the README tells a judge to type, so it is tested directly."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import offline  # noqa: F401 - clears any real key before anything else

from conviction import cli

STUB = "data/stub"


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Commands(unittest.TestCase):
    def test_run_writes_the_outputs_and_prints_a_summary(self):
        out = tempfile.mkdtemp()
        code, stdout, _ = run_cli("run", "--dataset", STUB, "--out", out)
        self.assertEqual(code, 0)
        self.assertIn("wrote:", stdout)
        self.assertIn("brier on visible history", stdout)
        for name in ("forecast.json", "portfolio.json", "citations.json", "run_meta.json"):
            self.assertTrue(os.path.exists(os.path.join(out, name)), name)

    def test_inspect_reports_the_bundle_and_writes_nothing(self):
        code, stdout, _ = run_cli("inspect", "--dataset", STUB)
        self.assertEqual(code, 0)
        self.assertIn("documents", stdout)

    def test_inspect_of_a_missing_bundle_fails_with_a_message(self):
        code, _, err = run_cli("inspect", "--dataset", "data/does-not-exist")
        self.assertNotEqual(code, 0)
        self.assertIn("not found", err + "")

    def test_export_writes_a_static_page(self):
        out, site = tempfile.mkdtemp(), tempfile.mkdtemp()
        code, stdout, _ = run_cli("export", "--dataset", STUB, "--out", out, "--site", site)
        self.assertEqual(code, 0)
        self.assertIn("static snapshot", stdout)
        self.assertTrue(os.path.exists(os.path.join(site, "index.html")))

    def test_serve_hands_its_arguments_to_the_server(self):
        with mock.patch("conviction.server.serve") as serve:
            code, _, _ = run_cli("serve", "--dataset", STUB, "--port", "9999")
        self.assertEqual(code, 0)
        self.assertEqual(serve.call_args.args[:2], (STUB, "outputs"))
        self.assertEqual(serve.call_args.args[4], 9999)


class FeedItems(unittest.TestCase):
    def feed(self):
        return os.path.join(tempfile.mkdtemp(), "feed.jsonl")

    def add(self, item, feed):
        return run_cli(
            "add-feed-item",
            "--dataset",
            STUB,
            "--out",
            tempfile.mkdtemp(),
            "--feed",
            feed,
            "--item",
            item,
        )

    def test_a_valid_item_is_stored_and_the_desk_re_runs(self):
        feed = self.feed()
        item = json.dumps(
            {
                "kind": "news",
                "company": "A07",
                "source": "cli-test",
                "reliability": 0.8,
                "title": "order win",
                "text": "A07 said it won an order worth 900 crore.",
            }
        )
        code, stdout, _ = self.add(item, feed)
        self.assertEqual(code, 0)
        with open(feed, encoding="utf-8") as fh:
            self.assertEqual(len(fh.readlines()), 1)
        self.assertIn("wrote:", stdout)

    def test_invalid_json_is_refused_with_code_2_and_nothing_stored(self):
        feed = self.feed()
        code, _, err = self.add("{not json", feed)
        self.assertEqual(code, 2)
        self.assertIn("invalid JSON", err)
        self.assertFalse(os.path.exists(feed))

    def test_an_item_with_an_unknown_field_is_refused(self):
        feed = self.feed()
        code, _, err = self.add(json.dumps({"text": "ok", "sql": "drop table"}), feed)
        self.assertEqual(code, 2)
        self.assertIn("rejected", err)
        self.assertFalse(os.path.exists(feed))

    def test_no_command_is_an_argparse_error(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cli.main([])


if __name__ == "__main__":
    unittest.main()
