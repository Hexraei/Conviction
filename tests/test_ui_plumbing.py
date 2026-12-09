"""What the terminal page needs from the server and the static export."""

import json
import os
import tempfile
import unittest
from wsgiref.simple_server import make_server

import offline  # noqa: F401 - clears any real key before anything else

# wsgi reads these once, on import: keep every write out of the tracked outputs/ and data/
os.environ.setdefault("CONVICTION_FEED", os.path.join(tempfile.mkdtemp(), "feed.jsonl"))
os.environ.setdefault("CONVICTION_OUT", tempfile.mkdtemp())
os.environ.setdefault("CONVICTION_DATASET", "data/stub")

from conviction import export, pipeline, shock  # noqa: E402


class Plumbing(unittest.TestCase):
    def test_certificate_is_read_when_present_and_empty_otherwise(self):
        self.assertEqual(export.read_certificate(tempfile.mkdtemp()), {})
        self.assertIn("companies", export.read_certificate("outputs"))

    def test_a_bad_preset_is_refused_with_the_valid_names(self):
        with self.assertRaises(shock.ShockError) as ctx:
            export.run_shock("data/stub", "nonsense")
        self.assertIn("macro", str(ctx.exception))

    def test_a_static_export_carries_certificate_and_the_three_shocks(self):
        out = tempfile.mkdtemp()
        run = pipeline.run("data/stub", out)
        with open(os.path.join(out, "certificate.json"), "w") as fh:
            json.dump({"companies": [], "fragility_range": [0, 0]}, fh)
        path = export.export(run, out, tempfile.mkdtemp())
        html = open(path, encoding="utf-8").read()
        blob = json.loads(
            html.split("window.__DATA__=", 1)[1]
            .split(";window.__STATIC__", 1)[0]
            .replace("<\\/", "</")
        )
        self.assertEqual(sorted(blob["shocks"]), ["fraud", "macro", "poison"])
        self.assertIn("certificate", blob)
        self.assertIn("<noscript>", html)  # the key numbers survive with scripts off
        self.assertIn("NO", html.upper())
        # a snapshot has no server, so the module has to be in the file, not linked
        self.assertNotIn('src="app.js"', html)
        self.assertIn('<script type="module">', html)
        self.assertIn("function renderForecast", html)


class ShockEndpoint(unittest.TestCase):
    """POST only, JSON only, one run at a time, repeats are served from memory."""

    def start(self):
        import threading

        import wsgi
        from conviction import server

        saved = (wsgi.DATASET, dict(wsgi._PATHS), dict(wsgi._CFG))
        self.addCleanup(lambda: (setattr(wsgi, "DATASET", saved[0]), wsgi._PATHS.update(saved[1])))
        wsgi.configure("data/stub", tempfile.mkdtemp(), os.path.join(tempfile.mkdtemp(), "f.jsonl"))
        httpd = make_server(
            "127.0.0.1",
            0,
            wsgi.application,
            server_class=server._Threading,
            handler_class=server._Quiet,
        )
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def call(self, port, method, body=None, ctype="application/json"):
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/shock",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": ctype},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, (json.loads(raw) if raw[:1] == b"{" else raw)

    def test_get_is_refused_and_post_needs_json(self):
        port = self.start()
        self.assertEqual(self.call(port, "GET")[0], 404)
        self.assertEqual(self.call(port, "POST", {"preset": "macro"}, ctype="text/plain")[0], 415)

    def test_a_shock_runs_and_a_bad_one_is_a_400(self):
        port = self.start()
        status, result = self.call(port, "POST", {"preset": "fraud", "company": "A21"})
        self.assertEqual(status, 200)
        self.assertIn("summary", result)
        self.assertEqual(self.call(port, "POST", {"preset": "nonsense"})[0], 400)
        self.assertEqual(
            self.call(port, "POST", {"preset": "fraud", "company": "A21; drop"})[0], 400
        )


class HostedApp(unittest.TestCase):
    """The hosted app has one function and no shock route, so the data must already be in it."""

    def get(self, path):
        import io

        import wsgi

        seen = {}
        body = wsgi.application(
            {"REQUEST_METHOD": "GET", "PATH_INFO": path, "wsgi.input": io.BytesIO()},
            lambda status, headers: seen.update(status=status),
        )
        return seen["status"], b"".join(body)

    def test_outputs_carry_the_three_shocks_and_the_certificate(self):
        status, body = self.get("/api/outputs")
        data = json.loads(body)
        self.assertTrue(status.startswith("200"))
        self.assertEqual(sorted(data["shocks"]), ["fraud", "macro", "poison"])
        self.assertTrue(data["certificate"].get("companies"))

    def test_a_cold_start_serves_the_committed_run_without_running_the_desk(self):
        from unittest import mock

        import wsgi

        wsgi._STATE.clear()
        with mock.patch.object(pipeline, "run", side_effect=AssertionError("ran the desk")):
            status, body = self.get("/api/outputs")
            self.assertTrue(status.startswith("200"))
            self.assertEqual(len(json.loads(body)["forecasts"]), 12)
            wsgi._STATE.clear()
            page = self.get("/")[1].decode()
        self.assertIn("<noscript>", page)
        self.assertNotIn("<!--NOSCRIPT-->", page)
        self.assertIn("Brier", page)

    def test_a_cold_start_payload_keeps_every_field_the_page_renders(self):
        import wsgi

        wsgi._STATE.clear()
        body = self.get("/api/outputs")[1]
        payload = json.loads(body)
        first = payload["forecasts"][0]
        for key in ("sector", "score", "thesis", "reasoning", "drivers"):
            self.assertIn(key, first, f"run_meta's trimmed forecast lost {key}")
        self.assertTrue(first["drivers"])
        explain = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "outputs", "explain.md"
        )
        with open(explain, encoding="utf-8") as fh:
            expected = fh.read()
        self.assertEqual(payload["explain_md"], expected)
        self.assertIn("In plain words:", payload["explain_md"])
        self.assertIn("Risk disclosures", payload["explain_md"])

    def test_the_payload_holds_no_absolute_path(self):
        import re

        import wsgi

        wsgi._STATE.clear()
        text = self.get("/api/outputs")[1].decode()
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertNotIn(root, text)
        self.assertIsNone(re.search(r"/(home|Users|tmp|var)/\w", text))
        out = pipeline.run(os.path.abspath("data/stub"), tempfile.mkdtemp())
        self.assertEqual(out["dataset"]["root"], "data/stub")

    def test_the_shock_route_takes_post_only_and_the_script_has_a_fallback(self):
        self.assertTrue(self.get("/api/shock")[0].startswith("404"))
        script = open("conviction/web/app.js", encoding="utf-8").read()
        self.assertIn("not available on the hosted demo", script)
        self.assertIn("if (stored && !company)", script)


if __name__ == "__main__":
    unittest.main()
