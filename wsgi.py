"""WSGI entry point so the same desk runs on a normal Python host.

    gunicorn wsgi:app                      # any container host
    vercel deploy                          # @vercel/python picks up `app`

The stdlib server in research_desk/server.py stays the default for local use;
this module exposes the identical routes for platforms that want WSGI.
"""
from __future__ import annotations

import json
import os
from typing import Dict, Iterable, List

from research_desk import pipeline, report

DATASET = os.environ.get("SIGNAL_DESK_DATASET", "data/stub")
OUT = os.environ.get("SIGNAL_DESK_OUT", "outputs")
FEED = os.environ.get("SIGNAL_DESK_FEED", "data/feed_extra.jsonl")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "research_desk", "web", "index.html")

_STATE: Dict = {}


def _feed_path() -> str:
    """Prefer the configured feed file, fall back to /tmp on read-only hosts."""
    try:
        os.makedirs(os.path.dirname(FEED) or ".", exist_ok=True)
        with open(FEED, "a", encoding="utf-8"):
            pass
        return FEED
    except OSError:
        fallback = "/tmp/signal-desk-feed.jsonl"
        os.makedirs("/tmp", exist_ok=True)
        return fallback


def _run() -> Dict:
    out = pipeline.run(DATASET, OUT, feed_path=_feed_path())
    try:
        report.write(out, OUT)
    except OSError:
        pass
    _STATE.clear()
    _STATE.update(out)
    return out


def _json(payload: Dict) -> List[bytes]:
    return [json.dumps(payload, ensure_ascii=False).encode("utf-8")]


def application(environ: Dict, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/") or "/"

    if method == "GET" and path in ("/", "/index.html"):
        with open(WEB, "rb") as fh:
            body = fh.read()
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"),
                                  ("Content-Length", str(len(body)))])
        return [body]

    if method == "GET" and path == "/api/outputs":
        if not _STATE:
            _run()
        body = _json(_STATE)
        start_response("200 OK", [("Content-Type", "application/json"),
                                  ("Content-Length", str(len(body[0])))])
        return body

    if method == "POST" and path == "/api/feed":
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        raw = environ["wsgi.input"].read(length).decode("utf-8") if length else "{}"
        try:
            item = json.loads(raw)
        except json.JSONDecodeError as exc:
            body = _json({"error": f"invalid JSON: {exc}"})
            start_response("400 Bad Request", [("Content-Type", "application/json"),
                                               ("Content-Length", str(len(body[0])))])
            return body
        if not item.get("text"):
            body = _json({"error": "an item needs text"})
            start_response("400 Bad Request", [("Content-Type", "application/json"),
                                               ("Content-Length", str(len(body[0])))])
            return body
        feed = _feed_path()
        with open(feed, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        out = _run()
        body = _json({"ok": True, "diff": out.get("diff_vs_previous", {}),
                      "feed_items_used": out.get("feed_items_used", [])})
        start_response("200 OK", [("Content-Type", "application/json"),
                                  ("Content-Length", str(len(body[0])))])
        return body

    body = [b"not found"]
    start_response("404 Not Found", [("Content-Type", "text/plain"),
                                     ("Content-Length", str(len(body[0])))])
    return body


app = application          # gunicorn wsgi:app / @vercel/python convention
