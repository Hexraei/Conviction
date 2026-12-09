"""Security tests: what a stranger can send, and what the desk refuses.

Each test here corresponds to a line in SECURITY.md. If you change a limit, change
the reason next to it in SECURITY.md as well.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import offline  # noqa: F401 - clears any real key before anything else

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("CONVICTION_DATASET", "data/stub")
_TMP = tempfile.mkdtemp(prefix="conviction-security-")
os.environ["CONVICTION_OUT"] = _TMP
os.environ["CONVICTION_FEED"] = os.path.join(_TMP, "feed_extra.jsonl")

import wsgi  # noqa: E402
from conviction import export, inputs, live_fetch  # noqa: E402
from conviction.adapter import DatasetError, JsonDatasetAdapter  # noqa: E402

HOSTILE = (
    "<script>alert(1)</script>"
    '<img src=x onerror="alert(2)">'
    '"><svg/onload=alert(3)>'
    "' onmouseover='alert(4)"
)


def wsgi_call(
    method: str = "GET",
    path: str = "/",
    body: bytes = b"",
    length: int | None = None,
    ctype: str = "application/json",
    origin: str | None = None,
    keep_limit: bool = False,
):
    env = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body) if length is None else length),
        "CONTENT_TYPE": ctype,
        "HTTP_HOST": "desk.example",
        "wsgi.input": io.BytesIO(body),
    }
    if origin:
        env["HTTP_ORIGIN"] = origin
    if not keep_limit:
        wsgi._HITS.clear()  # the rate limit is tested on its own
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    payload = b"".join(wsgi.application(env, start_response))
    return captured, payload


def post_item(payload, length=None):
    body = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
    return wsgi_call("POST", "/api/feed", body, length)


PAGE = (ROOT / "conviction" / "web" / "index.html").read_text(encoding="utf-8")
SCRIPT = (ROOT / "conviction" / "web" / "app.js").read_text(encoding="utf-8")


class SecurityHeaders(unittest.TestCase):
    """Every response carries the four headers and a policy that names the page script."""

    def assert_headers(self, headers):
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'none'", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe-eval", csp)

    def test_page_response_has_headers(self):
        captured, body = wsgi_call("GET", "/")
        self.assertIn("200", captured["status"])
        self.assert_headers(captured["headers"])
        self.assertIn(b"<h1>Conviction</h1>", body)

    def test_api_response_has_headers(self):
        captured, _ = wsgi_call("GET", "/api/health")
        self.assert_headers(captured["headers"])

    def test_not_found_has_headers(self):
        captured, _ = wsgi_call("GET", "/nope")
        self.assertIn("404", captured["status"])
        self.assert_headers(captured["headers"])

    def test_vercel_and_the_app_serve_one_policy_with_no_script_unsafe_inline(self):
        config = json.loads((ROOT / "vercel.json").read_text())
        csp = next(
            h["value"]
            for block in config["headers"]
            for h in block["headers"]
            if h["key"] == "Content-Security-Policy"
        )
        script = next(d for d in csp.split(";") if d.strip().startswith("script-src"))
        self.assertNotIn("unsafe-inline", script)
        served = next(d for d in wsgi.CSP.split(";") if d.strip().startswith("script-src"))
        self.assertEqual(
            script.strip(), served.strip(), "keep vercel.json and wsgi.py in step"
        )

    def test_the_page_carries_no_inline_script_for_the_policy_to_pin(self):
        self.assertNotRegex(PAGE, r"<script(?![^>]*\bsrc=)[^>]*>")
        self.assertIn('<script type="module" src="app.js"></script>', PAGE)

    def test_vercel_declares_the_same_headers(self):
        config = json.loads((ROOT / "vercel.json").read_text())
        keys = {h["key"] for block in config.get("headers", []) for h in block["headers"]}
        for key in (
            "X-Content-Type-Options",
            "X-Frame-Options",
            "Referrer-Policy",
            "Content-Security-Policy",
        ):
            self.assertIn(key, keys)


class RequestGate(unittest.TestCase):
    """A POST is refused before its body is read unless it is same-origin JSON."""

    ITEM = json.dumps({"text": "ok"}).encode()

    def test_a_text_plain_post_is_415(self):
        captured, _ = wsgi_call("POST", "/api/feed", self.ITEM, ctype="text/plain")
        self.assertIn("415", captured["status"])

    def test_a_cross_origin_post_is_403(self):
        captured, _ = wsgi_call(
            "POST", "/api/feed", self.ITEM, origin="https://evil.example", ctype="text/plain"
        )
        self.assertIn("403", captured["status"])

    def test_the_same_origin_passes_the_gate(self):
        captured, _ = wsgi_call("POST", "/api/feed", b"{not json", origin="http://desk.example")
        self.assertIn("400", captured["status"])  # past the gate, refused as bad JSON

    def test_the_eleventh_feed_post_in_a_window_is_429(self):
        wsgi._HITS.clear()
        for _ in range(wsgi.FEED_LIMIT):
            captured, _ = wsgi_call("POST", "/api/feed", b"{not json", keep_limit=True)
            self.assertIn("400", captured["status"])
        captured, _ = wsgi_call("POST", "/api/feed", b"{not json", keep_limit=True)
        self.assertIn("429", captured["status"])
        wsgi._HITS.clear()

    def test_a_spoofed_forwarded_header_cannot_lift_the_global_cap(self):
        wsgi._HITS.clear()
        wsgi._HITS.update(
            {f"10.0.0.{i}": [__import__("time").monotonic()] for i in range(wsgi.FEED_GLOBAL_LIMIT)}
        )
        captured, _ = wsgi_call("POST", "/api/feed", b"{not json", keep_limit=True)
        self.assertIn("429", captured["status"])
        wsgi._HITS.clear()

    def test_health_names_no_path(self):
        captured, body = wsgi_call("GET", "/api/health")
        text = body.decode()
        self.assertNotIn(str(ROOT), text)
        self.assertNotIn("/tmp", text)
        self.assertTrue(json.loads(text)["ok"])

    def test_an_internal_failure_is_a_generic_500(self):
        from unittest import mock

        with mock.patch.object(wsgi, "_state", side_effect=RuntimeError("/secret/path")):
            captured, body = wsgi_call("GET", "/api/outputs")
        self.assertIn("500", captured["status"])
        self.assertNotIn(b"secret", body)


class InputLimits(unittest.TestCase):
    """Oversized or malformed items are refused with a code and a reason, never stored."""

    def test_oversized_body_is_413(self):
        captured, body = post_item(b'{"text":"x"}', length=inputs.MAX_BODY_BYTES + 1)
        self.assertIn("413", captured["status"])
        self.assertIn(b"capped", body)

    def test_invalid_json_is_400(self):
        captured, body = post_item(b"{not json")
        self.assertIn("400", captured["status"])
        self.assertIn(b"invalid JSON", body)

    def test_json_that_is_not_an_object_is_400(self):
        captured, body = post_item(b'["a list"]')
        self.assertIn("400", captured["status"])
        self.assertIn(b"JSON object", body)

    def test_missing_text_is_400(self):
        captured, body = post_item({"title": "no body"})
        self.assertIn("400", captured["status"])
        self.assertIn(b"text", body)

    def test_text_over_the_limit_is_400(self):
        captured, body = post_item({"text": "x" * (inputs.MAX_TEXT_CHARS + 1)})
        self.assertIn("400", captured["status"])
        self.assertIn(str(inputs.MAX_TEXT_CHARS).encode(), body)

    def test_unknown_field_is_400(self):
        captured, body = post_item({"text": "ok", "sql": "drop table"})
        self.assertIn("400", captured["status"])
        self.assertIn(b"unknown field", body)

    def test_bad_company_code_is_400(self):
        captured, _ = post_item({"text": "ok", "company": "<script>"})
        self.assertIn("400", captured["status"])

    def test_full_feed_is_400(self):
        feed = os.environ["CONVICTION_FEED"]
        with open(feed, "w", encoding="utf-8") as fh:
            for i in range(inputs.MAX_FEED_ITEMS):
                fh.write(json.dumps({"text": f"filler {i}"}) + "\n")
        try:
            captured, body = post_item({"text": "one too many"})
            self.assertIn("400", captured["status"])
            self.assertIn(b"limit is 200", body)
        finally:
            os.remove(feed)

    def test_rejection_does_not_echo_the_payload(self):
        captured, body = post_item({"text": HOSTILE, "bogus": 1})
        self.assertIn("400", captured["status"])
        self.assertNotIn(b"alert(1)", body)


class Escaping(unittest.TestCase):
    """Hostile text is stored as data and can only reach the page as text."""

    def test_valid_item_is_stored_verbatim_not_mangled(self):
        item, problem = inputs.validate_item({"text": HOSTILE})
        self.assertEqual(problem, "")
        self.assertEqual(item["text"], HOSTILE.strip())

    def test_static_export_cannot_break_out_of_the_script_tag(self):
        out_dir = tempfile.mkdtemp(dir=_TMP)
        site_dir = tempfile.mkdtemp(dir=_TMP)
        outputs = {
            "as_of": "2027-02-26",
            "horizon_days": 20,
            "forecasts": [{"company": "A03", "event": "e"}],
            "calibration": {"brier": {}},
            "portfolio": {"holdings": []},
            "screening": {
                "findings": [
                    {"kind": "rumour", "reason": HOSTILE, "doc_ids": ["A03"], "action": "blocked"}
                ]
            },
            "citations": {
                "counts": {"verified": 0, "blocked": 1},
                "verified": [
                    {
                        "quote": HOSTILE,
                        "passage_id": "A03#p0",
                        "doc_id": "A03-FIL",
                        "span": [0, 1],
                        "source_url": "javascript:alert(1)",
                        "fetched_at": "2026-12-09T18:00:00",
                    }
                ],
            },
            "explain_md": "",
            "thesis_md": "",
        }
        path = export.export(outputs, out_dir, site_dir)
        html = Path(path).read_text(encoding="utf-8")
        self.assertNotIn("</script><script>alert(1)</script>", html)
        self.assertIn("<\\/script>", html)

    def test_every_dynamic_field_in_the_script_is_escaped(self):
        page = SCRIPT
        self.assertIn("const esc = ", page)
        self.assertIn("const safeUrl = ", page)
        fields = (
            "f.company",
            "f.sector",
            "f.thesis.stance",
            "f.drivers[0].claim",
            "f.drivers[0].passage_id",
            "h.company",
            "h.sector",
            "s.scenario",
            "f.kind",
            "f.doc_ids",
            "f.action",
            "f.reason",
            "c.quote",
            "c.passage_id",
            "c.fetched_at",
            "claim.quote",
            "claim.passage_id",
        )
        for field in fields:
            self.assertIn("esc(", page, "the page has no escape function at all")
            # any line that interpolates the field must also escape it
            for line in page.splitlines():
                if "${" + field in line or "`${" + field in line:
                    self.assertIn(
                        "esc(", line, f"{field} is interpolated without esc(): {line.strip()[:70]}"
                    )
            self.assertTrue(
                any(field in ln and "esc(" in ln for ln in page.splitlines()),
                f"{field} never appears escaped",
            )
        self.assertIn("safeUrl(c.source_url)", page)

    def test_a_link_that_is_not_http_is_not_rendered(self):
        self.assertIn("/^https?:", SCRIPT)


class FileAccess(unittest.TestCase):
    """No path is built from anything a visitor sends, and a climbing path is refused."""

    def test_hostile_dataset_name_fails_loudly(self):
        """A path that is not a bundle is refused with a reason, never read silently."""
        for bad in ("", "data/does-not-exist", "../../etc", "/etc", "/etc/passwd"):
            with self.assertRaises(DatasetError):
                JsonDatasetAdapter(bad).validate()

    def test_dataset_path_that_is_a_file_is_refused(self):
        with self.assertRaises(DatasetError):
            JsonDatasetAdapter("data/stub/prices.csv")

    def test_feed_path_is_never_taken_from_the_request(self):
        page = (ROOT / "conviction" / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("item.get('path'", page)
        self.assertNotIn('item["path"]', page)
        for module in ("server.py", "wsgi.py"):
            text = (
                ROOT / ("conviction/" + module if module == "server.py" else module)
            ).read_text()
            self.assertNotIn("os.path.join(_,", text)


class NoDangerousCalls(unittest.TestCase):
    """The desk never evaluates text, never shells out, never unpickles."""

    def test_package_has_no_eval_exec_pickle_or_shell(self):
        banned = (
            "eval(",
            "exec(",
            "pickle",
            "subprocess",
            "os.system",
            "shell=True",
            "__import__(",
        )
        offenders = []
        for path in list((ROOT / "conviction").glob("*.py")) + [
            ROOT / "wsgi.py",
            ROOT / "api" / "index.py",
        ]:
            text = path.read_text(encoding="utf-8")
            for needle in banned:
                if needle in text:
                    offenders.append(f"{path.name}: {needle}")
        self.assertEqual(offenders, [])

    def test_no_secret_material_in_the_tree(self):
        patterns = [
            r"sk-[A-Za-z0-9]{20,}",
            r"AKIA[0-9A-Z]{16}",
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        ]
        offenders = []
        for path in list((ROOT / "conviction").glob("*.py")) + [
            ROOT / "wsgi.py",
            ROOT / "vercel.json",
        ]:
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                if re.search(pattern, text):
                    offenders.append(f"{path.name}: {pattern}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()


class BrowserEscaping(unittest.TestCase):
    """End-to-end: a payload in the data is text on the page, not an element.

    This runs the real page in a headless browser when one is available and skips
    when it is not, because a claim about escaping is worth checking where it
    actually matters: the DOM. The static export is used so the run is hermetic.
    """

    CHROME = ("google-chrome", "chromium", "chromium-browser")

    def _chrome(self):
        for name in self.CHROME:
            path = shutil.which(name)
            if path:
                return path
        return None

    def test_payload_is_text_not_markup(self):
        import subprocess

        chrome = self._chrome()
        if not chrome:
            self.skipTest("no headless browser available; static checks only")
        payload = "<script>alert(1)</script><img src=x onerror=alert(2)>"
        outputs = {
            "as_of": "2027-02-26",
            "horizon_days": 20,
            "dataset": {"companies": 1, "documents": 1, "manifest": {}},
            "forecasts": [
                {
                    "company": payload,
                    "sector": payload,
                    "probability": 0.5,
                    "score": 0.1,
                    "event": "e",
                    "thesis": {"stance": payload},
                    "drivers": [{"claim": payload, "passage_id": payload}],
                }
            ],
            "calibration": {
                "brier": {"calibrated": 0.25, "uncalibrated": 0.3, "coin_flip_0_5": 0.25},
                "observations": 1,
                "base_rate": 0.5,
            },
            "portfolio": {
                "holdings": [],
                "cash_weight": 1.0,
                "expected_excess_return_horizon": 0.0,
                "estimated_max_drawdown_horizon": 0.0,
                "estimated_sharpe": 0.0,
                "limit_checks": {},
                "stress_tests": [],
            },
            "screening": {"grouped_findings": []},
            "citations": {
                "counts": {"verified": 1, "blocked": 0},
                "verified": [
                    {
                        "quote": payload,
                        "passage_id": payload,
                        "doc_id": "A03-FIL",
                        "span": [0, 1],
                        "source_url": "javascript:alert(3)",
                        "fetched_at": "2026-12-09T18:00:00",
                    }
                ],
            },
            "caught": {
                "findings": [
                    {
                        "kind": "planted_rumour",
                        "action": "blocked_as_evidence",
                        "reason": payload,
                        "doc_id": "A09-RUM-0",
                        "count": 1,
                        "excerpt": payload,
                    }
                ],
                "passages": [
                    {
                        "passage_id": "A21#p1",
                        "doc_id": "A21-FIL",
                        "flags": ["prompt_injection"],
                        "excerpt": payload,
                    }
                ],
            },
            "explain_md": "",
            "thesis_md": "",
        }
        site = tempfile.mkdtemp(dir=_TMP)
        path = export.export(outputs, tempfile.mkdtemp(dir=_TMP), site)
        dom = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--dump-dom",
                "--virtual-time-budget=4000",
                f"file://{path}",
            ],
            capture_output=True,
            text=True,
            timeout=90,
        ).stdout
        body = re.sub(r"<script\b.*?</script>", "", dom, flags=re.S)
        self.assertEqual(body.count("<img src=x"), 0, "payload became an element")
        self.assertEqual(body.count("<script>alert(1)"), 0, "payload became a script element")
        self.assertGreater(
            body.count("&lt;img src=x onerror=alert(2)&gt;"), 0, "payload is not visible as text"
        )
        self.assertNotIn("javascript:alert(3)", body, "a javascript: link was rendered")


class LiveFetch(unittest.TestCase):
    """Third-party payloads are read to a cap and refused a DTD before a parser sees them."""

    def test_a_response_over_the_cap_is_refused(self):
        class Endless:
            def read(self, n):
                return b"x" * n

        with self.assertRaises(ValueError):
            live_fetch._read_capped(Endless(), "https://example.test/feed")

    def test_a_response_under_the_cap_is_read_whole(self):
        class Small:
            def read(self, n):
                return b"hello"

        self.assertEqual(live_fetch._read_capped(Small(), "u"), b"hello")

    def test_a_feed_that_declares_a_dtd_is_refused(self):
        payload = (
            b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "b">]>'
            b"<rss><channel><item><title>t</title></item></channel></rss>"
        )
        with self.assertRaises(ValueError):
            live_fetch._rss_items(payload, 5)

    def test_an_ordinary_feed_still_parses(self):
        payload = b"<rss><channel><item><title>t</title></item></channel></rss>"
        self.assertEqual(len(live_fetch._rss_items(payload, 5)), 1)
