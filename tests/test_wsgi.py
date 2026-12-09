"""The deployment entry point answers the same routes as the local server."""

from __future__ import annotations

import gzip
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


def request(method: str, path: str, headers: dict[str, str] | None = None):
    """A GET with request headers set, returning the status, the headers as a dict, the body."""
    env: dict = {}
    setup_testing_defaults(env)
    env["REQUEST_METHOD"] = method
    env["PATH_INFO"] = path
    env["wsgi.input"] = io.BytesIO(b"")
    env["CONTENT_LENGTH"] = "0"
    env.update(headers or {})
    captured: dict = {}

    def start(status, sent):
        captured["status"] = status
        captured["headers"] = dict(sent)

    payload = b"".join(wsgi.app(env, start))
    return captured["status"], captured["headers"], payload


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


class Transfer(unittest.TestCase):
    """The two large bodies are gzipped when the client allows it and revalidated by ETag."""

    def test_outputs_are_gzipped_and_a_repeat_is_a_304(self):
        _, plain_headers, plain = request("GET", "/api/outputs")
        status, headers, body = request(
            "GET", "/api/outputs", {"HTTP_ACCEPT_ENCODING": "gzip, deflate"}
        )
        self.assertTrue(status.startswith("200"))
        self.assertEqual(headers["Content-Encoding"], "gzip")
        self.assertEqual(headers["Vary"], "Accept-Encoding")
        self.assertLess(len(body), len(plain) / 3, "gzip must actually shrink the payload")
        self.assertEqual(gzip.decompress(body), plain)
        self.assertEqual(headers["ETag"], plain_headers["ETag"], "one entity, two encodings")

        status, echoed, body = request(
            "GET", "/api/outputs", {"HTTP_IF_NONE_MATCH": plain_headers["ETag"]}
        )
        self.assertTrue(status.startswith("304"))
        self.assertEqual(body, b"")
        self.assertEqual(echoed["ETag"], plain_headers["ETag"])

    def test_the_page_is_cached_and_compressed_the_same_way(self):
        _, headers, plain = request("GET", "/")
        self.assertIn("must-revalidate", headers["Cache-Control"])
        self.assertIn("ETag", headers)
        _, gzipped, body = request("GET", "/", {"HTTP_ACCEPT_ENCODING": "gzip"})
        self.assertEqual(gzipped["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(body), plain)

    def test_the_script_is_served_as_javascript_and_cached_like_the_page(self):
        status, headers, body = request("GET", "/app.js")
        self.assertTrue(status.startswith("200"))
        self.assertIn("javascript", headers["Content-Type"])
        self.assertIn("ETag", headers)
        self.assertIn(b"function renderForecast", body)
        again = request("GET", "/app.js", {"HTTP_IF_NONE_MATCH": headers["ETag"]})
        self.assertTrue(again[0].startswith("304"))

    def test_a_client_that_refuses_gzip_gets_the_bytes_uncompressed(self):
        _, headers, body = request("GET", "/api/outputs", {"HTTP_ACCEPT_ENCODING": "gzip;q=0"})
        self.assertNotIn("Content-Encoding", headers)
        self.assertEqual(len(json.loads(body)["forecasts"]), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
