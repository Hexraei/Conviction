"""A dependency-free UI so a judge can add a feed item and re-run live."""

from __future__ import annotations

import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import export, inputs, pipeline, report
from .shock import ShockError

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
_LOCK = threading.Lock()
_STATE: dict = {}
_SHOCKS: dict = {}


class Handler(BaseHTTPRequestHandler):
    dataset = "data/stub"
    out = "outputs"
    feed = "data/feed_extra.jsonl"
    as_of: str | None = None

    def log_message(self, fmt, *args):  # keep the console clean
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(WEB, "index.html"), encoding="utf-8") as fh:
                page = fh.read().replace("<!--NOSCRIPT-->", export.static_summary(_STATE))
            self._send(200, page.encode(), "text/html; charset=utf-8")
            return
        if path == "/api/outputs":
            self._json(
                200,
                dict(_STATE, certificate=export.read_certificate(self.out))
                if _STATE
                else {"empty": True},
            )
            return
        self._send(404, b"not found", "text/plain")

    def _shock(self, payload: dict) -> None:
        """POST /api/shock {preset, company}. JSON only (a cross-site form cannot send it), one
        run at a time, and each answer is kept: the desk is deterministic, so a repeat is free."""
        preset, company = (
            str(payload.get("preset") or ""),
            str(payload.get("company") or "").upper(),
        )
        if company and not re.fullmatch(r"[A-Z0-9]{1,12}", company):
            self._json(400, {"error": "company must be a short code such as A21"})
            return
        key = (self.dataset, preset, company)
        with _LOCK:  # shock runs clear model keys from os.environ for their duration
            if key not in _SHOCKS:
                try:
                    result = export.run_shock(self.dataset, preset, company)
                except ShockError as exc:
                    self._json(400, {"error": str(exc)})
                    return
                if len(_SHOCKS) >= 32:
                    _SHOCKS.pop(next(iter(_SHOCKS)))
                _SHOCKS[key] = result
            self._json(200, _SHOCKS[key])

    def do_POST(self):
        route = self.path.split("?", 1)[0]
        if route not in ("/api/feed", "/api/shock"):
            self._send(404, b"not found", "text/plain")
            return
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            self._json(415, {"error": "send application/json"})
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
        if route == "/api/shock":
            self._shock(payload if isinstance(payload, dict) else {})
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
            out = pipeline.run(
                self.dataset, self.out, feed_path=self.feed, as_of=self.as_of, model_focus=focus
            )
            report.write(out, self.out)
            _STATE.clear()
            _STATE.update(out)
        self._json(
            200,
            {
                "ok": True,
                "diff": out.get("diff_vs_previous", {}),
                "feed_items_used": out.get("feed_items_used", []),
            },
        )


def _feed_count(path: str) -> int:
    """How many items the feed already holds, so a run cannot grow without bound."""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def serve(
    dataset: str, out: str, feed: str, host: str, port: int, as_of: str | None = None
) -> None:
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
