"""The deployment entry point answers the same routes as the local server."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from wsgiref.util import setup_testing_defaults

import offline  # noqa: F401 - clears any real key before anything else

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("CONVICTION_FEED", os.path.join(tempfile.mkdtemp(), "feed.jsonl"))
os.environ.setdefault("CONVICTION_DATASET", "data/stub")  # never hit the network in tests
os.environ.setdefault("CONVICTION_OUT", tempfile.mkdtemp())

import wsgi  # noqa: E402


def call(method: str, path: str, body: str = ""):
    env = {}
    setup_testing_defaults(env)
    env["REQUEST_METHOD"] = method
    env["PATH_INFO"] = path
    raw = body.encode()
    env["wsgi.input"] = io.BytesIO(raw)
    env["CONTENT_LENGTH"] = str(len(raw))
    env["CONTENT_TYPE"] = "application/json"
    captured = {}

    def start(status, headers):
        captured["status"] = status
        captured["headers"] = headers

    payload = b"".join(wsgi.app(env, start))
    return captured["status"], payload


class WsgiApp(unittest.TestCase):
    def test_index_is_served(self):
        status, page = call("GET", "/")
        self.assertTrue(status.startswith("200"))
        self.assertIn(b"Conviction", page)

    def test_outputs_are_json(self):
        status, body = call("GET", "/api/outputs")
        self.assertTrue(status.startswith("200"))
        data = json.loads(body)
        self.assertEqual(len(data["forecasts"]), 12)
        self.assertIn("citations", data)

    def test_feed_post_reruns_and_returns_a_diff(self):
        status, body = call(
            "POST",
            "/api/feed",
            json.dumps(
                {
                    "kind": "news",
                    "company": "A07",
                    "source": "wsgi-test",
                    "reliability": 0.8,
                    "title": "order win",
                    "text": "A07 said it won an order worth 900 crore with execution starting "
                    "next quarter.",
                }
            ),
        )
        self.assertTrue(status.startswith("200"))
        payload = json.loads(body)
        self.assertTrue(payload["ok"])
        self.assertIn("diff", payload)

    def test_bad_json_is_rejected(self):
        status, _ = call("POST", "/api/feed", "{not json")
        self.assertTrue(status.startswith("400"))

    def test_unknown_path_is_404(self):
        self.assertTrue(call("GET", "/nope")[0].startswith("404"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
