"""A dependency-free UI so a judge can add a feed item and re-run live."""
from __future__ import annotations

import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional

from urllib.parse import parse_qs, urlparse

from . import export, inputs, pipeline, report
from .shock import ShockError

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
_LOCK = threading.Lock()
_STATE: Dict = {}


class Handler(BaseHTTPRequestHandler):
    dataset = "data/stub"
    out = "outputs"
    feed = "data/feed_extra.jsonl"
    as_of: Optional[str] = None

    def log_message(self, fmt, *args):        # keep the console clean
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: Dict) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(WEB, "index.html"), "rb") as fh:
                self._send(200, fh.read(), "text/html; charset=utf-8")
            return
        if path == "/api/outputs":
            self._json(200, dict(_STATE, certificate=export.read_certificate(self.out)) if _STATE
                       else {"empty": True})
            return
        if path == "/api/shock":
            query = parse_qs(urlparse(self.path).query)
            company = (query.get("company") or [""])[0].upper()
            if company and not re.fullmatch(r"[A-Z0-9]{1,12}", company):
                self._json(400, {"error": "company must be a short code such as A21"})
                return
            try:
                result = export.run_shock(self.dataset, (query.get("preset") or [""])[0], company)
            except ShockError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, result)
            return
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/feed":
            self._send(404, b"not found", "text/plain")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._json(400, {"error": "Content-Length must be a number"})
            return
        problem = inputs.check_body_size(length)
        if problem:
            self._json(413, {"error": problem})
            return
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else "{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            self._json(400, {"error": f"invalid JSON: {exc}"})
            return
        item, problem = inputs.validate_item(payload)
        if problem:
            self._json(400, {"error": problem})
            return
        with _LOCK:
            problem = inputs.check_feed_room(_feed_count(self.feed))
            if problem:
                self._json(400, {"error": problem})
                return
            os.makedirs(os.path.dirname(self.feed) or ".", exist_ok=True)
            with open(self.feed, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            # the live re-run argues the company whose feed item was added, and nothing
            # else: the rest of the page keeps the arguments it already had
            focus = [str(item["company"]).upper()] if item.get("company") else None
            out = pipeline.run(self.dataset, self.out, feed_path=self.feed,
                               as_of=self.as_of, model_focus=focus)
            report.write(out, self.out)
            _STATE.clear()
            _STATE.update(out)
        self._json(200, {"ok": True, "diff": out.get("diff_vs_previous", {}),
                         "feed_items_used": out.get("feed_items_used", [])})


def _feed_count(path: str) -> int:
    """How many items the feed already holds, so a run cannot grow without bound."""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def serve(dataset: str, out: str, feed: str, host: str, port: int, as_of: Optional[str] = None) -> None:
    Handler.dataset, Handler.out, Handler.feed, Handler.as_of = dataset, out, feed, as_of
    out_run = pipeline.run(dataset, out, feed_path=feed, as_of=as_of)
    report.write(out_run, out)
    _STATE.update(out_run)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Conviction on http://{host}:{port}  (dataset {dataset}, cutoff {out_run['as_of']})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
