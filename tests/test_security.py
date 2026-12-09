"""Security tests: what a stranger can send, and what the desk refuses.

Each test here corresponds to a line in SECURITY.md. If you change a limit, change
the reason next to it in SECURITY.md as well.
"""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("CONVICTION_DATASET", "data/stub")
_TMP = tempfile.mkdtemp(prefix="conviction-security-")
os.environ["CONVICTION_OUT"] = _TMP
os.environ["CONVICTION_FEED"] = os.path.join(_TMP, "feed_extra.jsonl")

import wsgi                                              # noqa: E402
from conviction import export, inputs                    # noqa: E402
from conviction.adapter import DatasetError, JsonDatasetAdapter   # noqa: E402

HOSTILE = (
    '<script>alert(1)</script>'
    '<img src=x onerror="alert(2)">'
    '"><svg/onload=alert(3)>'
    "' onmouseover='alert(4)"
)


def wsgi_call(method: str = "GET", path: str = "/", body: bytes = b"", length: int = None):
    env = {"REQUEST_METHOD": method, "PATH_INFO": path,
           "CONTENT_LENGTH": str(len(body) if length is None else length),
           "wsgi.input": io.BytesIO(body)}
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    payload = b"".join(wsgi.application(env, start_response))
    return captured, payload


def post_item(payload, length=None):
    body = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
    return wsgi_call("POST", "/api/feed", body, length)


class SecurityHeaders(unittest.TestCase):
    """Every response carries the four headers and a policy that names the page script."""

    def assert_headers(self, headers):
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'none'", csp)
        self.assertIn("script-src 'sha256-", csp)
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

    def test_vercel_declares_the_same_headers(self):
        config = json.loads((ROOT / "vercel.json").read_text())
        keys = {h["key"] for block in config.get("headers", []) for h in block["headers"]}
        for key in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy",
                    "Content-Security-Policy"):
            self.assertIn(key, keys)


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
        outputs = {"as_of": "2027-02-26", "horizon_days": 20,
                   "forecasts": [{"company": "A03", "event": "e"}],
                   "calibration": {"brier": {}}, "portfolio": {"holdings": []},
                   "screening": {"findings": [{"kind": "rumour", "reason": HOSTILE,
                                               "doc_ids": ["A03"], "action": "blocked"}]},
                   "citations": {"counts": {"verified": 0, "blocked": 1},
                                 "verified": [{"quote": HOSTILE, "passage_id": "A03#p0",
                                               "doc_id": "A03-FIL", "span": [0, 1],
                                               "source_url": "javascript:alert(1)",
                                               "fetched_at": "2026-12-09T18:00:00"}]},
                   "explain_md": "", "thesis_md": ""}
        path = export.export(outputs, out_dir, site_dir)
        html = Path(path).read_text(encoding="utf-8")
        self.assertNotIn("</script><script>alert(1)</script>", html)
        self.assertIn("<\\/script>", html)

    def test_every_dynamic_field_on_the_page_is_escaped(self):
        page = (ROOT / "conviction" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("const esc = ", page)
        self.assertIn("const safeUrl = ", page)
        for field in ("f.company", "f.sector", "f.thesis.stance", "f.drivers[0].claim",
                      "f.drivers[0].passage_id", "h.company", "h.sector", "s.scenario",
                      "f.kind", "f.doc_ids", "f.action", "f.reason", "c.quote",
                      "c.passage_id", "c.fetched_at"):
            line = next((ln for ln in page.splitlines() if field in ln), "")
            self.assertIn("esc(", line, f"{field} reaches the page without esc()")
        self.assertIn("safeUrl(c.source_url)", page)

    def test_a_link_that_is_not_http_is_not_rendered(self):
        page = (ROOT / "conviction" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("/^https?:", page)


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
            text = (ROOT / ("conviction/" + module if module == "server.py" else module)).read_text()
            self.assertNotIn("os.path.join(_,", text)


class NoDangerousCalls(unittest.TestCase):
    """The desk never evaluates text, never shells out, never unpickles."""

    def test_package_has_no_eval_exec_pickle_or_shell(self):
        banned = ("eval(", "exec(", "pickle", "subprocess", "os.system", "shell=True",
                  "__import__(")
        offenders = []
        for path in list((ROOT / "conviction").glob("*.py")) + [ROOT / "wsgi.py", ROOT / "api" / "index.py"]:
            text = path.read_text(encoding="utf-8")
            for needle in banned:
                if needle in text:
                    offenders.append(f"{path.name}: {needle}")
        self.assertEqual(offenders, [])

    def test_no_secret_material_in_the_tree(self):
        patterns = [r"sk-[A-Za-z0-9]{20,}", r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"]
        offenders = []
        for path in list((ROOT / "conviction").glob("*.py")) + [ROOT / "wsgi.py", ROOT / "vercel.json"]:
            text = path.read_text(encoding="utf-8")
            for pattern in patterns:
                if re.search(pattern, text):
                    offenders.append(f"{path.name}: {pattern}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
