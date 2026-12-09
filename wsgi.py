"""The Conviction app as a WSGI callable: one app, every host.

    gunicorn wsgi:app        # any container or VM host
    vercel deploy            # api/index.py re-exports this app; see vercel.json

Hosts with a read-only filesystem (Vercel, most serverless platforms) get their
writes redirected to a temp directory chosen at runtime. The committed outputs
and the committed data cache stay the read-only baseline, so a cold start can
answer without touching the network.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import tempfile

from conviction import export, inputs, pipeline, report

HERE = os.path.dirname(os.path.abspath(__file__))
# Default to the committed stub, resolved from this file so the working directory
# cannot change which dataset the app serves. A cold Vercel start must not try a
# live pull: there is no cache there and the first request would hang.
DATASET = os.environ.get("CONVICTION_DATASET") or os.path.join(HERE, "data", "stub")
DATASET = DATASET if DATASET in ("live", "live-nse") else os.path.abspath(DATASET)
WEB = os.path.join(HERE, "conviction", "web", "index.html")
REPO_OUTPUTS = os.path.join(HERE, "outputs")
REPO_CACHE = os.path.join(HERE, "data", "cache", "live")
MAX_BODY_BYTES = inputs.MAX_BODY_BYTES  # Vercel's request body cap, enforced in one place

_STATE: dict = {}
_DIRS: dict[str, str] = {}

# Every response carries these. They are cheap, they close the obvious holes
# (sniffing, framing, referrer leakage) and a reviewer can check them with curl.
SECURITY_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "geolocation=(), microphone=(), camera=()"),
]


def _csp() -> str:
    """A strict policy that names this page's own inline script by sha256.

    The page ships as one file with its script inline, so the policy allows exactly
    that script and nothing else: no remote script, no eval, no framing. Inline
    style attributes are allowed because the page sets bar widths through style,
    which cannot execute code.
    """
    if "csp" not in _DIRS:
        try:
            with open(WEB, encoding="utf-8") as fh:
                html = fh.read()
        except OSError:
            html = ""
        hashes = [
            "'sha256-"
            + base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode()
            + "'"
            for m in re.finditer(r"<script>(.*?)</script>", html, re.S)
        ]
        _DIRS["csp"] = (
            "default-src 'none'; script-src "
            + (" ".join(hashes) if hashes else "'none'")
            + "; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )
    return _DIRS["csp"]


def _writable(preferred: str, prefix: str) -> str:
    """Use the repo path when it is writable, otherwise a temp dir chosen now."""
    try:
        os.makedirs(preferred, exist_ok=True)
        probe = os.path.join(preferred, ".write-test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        return preferred
    except OSError:
        return tempfile.mkdtemp(prefix=prefix)


def _out_dir() -> str:
    if "out" not in _DIRS:
        _DIRS["out"] = os.environ.get("CONVICTION_OUT") or _writable(
            REPO_OUTPUTS, "conviction-out-"
        )
    return _DIRS["out"]


def _feed_path() -> str:
    if "feed" not in _DIRS:
        _DIRS["feed"] = os.environ.get("CONVICTION_FEED") or os.path.join(
            _writable(os.path.join(HERE, "data"), "conviction-feed-"), "feed_extra.jsonl"
        )
    return _DIRS["feed"]


def _cache_dir() -> str | None:
    """On a read-only host, copy the committed cache to /tmp so live runs still work."""
    if "cache" not in _DIRS:
        if os.path.isdir(REPO_CACHE):
            probe = os.path.join(REPO_CACHE, ".write-test")
            try:
                with open(probe, "w", encoding="utf-8") as fh:
                    fh.write("ok")
                os.remove(probe)
                _DIRS["cache"] = REPO_CACHE
            except OSError:
                target = os.path.join(tempfile.mkdtemp(prefix="conviction-cache-"), "live")
                shutil.copytree(REPO_CACHE, target)
                _DIRS["cache"] = target
        else:
            _DIRS["cache"] = os.path.join(tempfile.mkdtemp(prefix="conviction-cache-"), "live")
    return _DIRS["cache"]


def _feed_count(path: str) -> int:
    """How many items the feed already holds, so a run cannot grow without bound."""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def _run() -> dict:
    out = pipeline.run(DATASET, _out_dir(), feed_path=_feed_path())
    try:
        report.write(out, _out_dir())
    except OSError:
        pass
    _STATE.clear()
    _STATE.update(out)
    return out


def _respond(start_response, status: str, payload: bytes, ctype: str):
    headers = [("Content-Type", ctype), ("Content-Length", str(len(payload)))]
    headers += SECURITY_HEADERS + [("Content-Security-Policy", _csp())]
    start_response(status, headers)
    return [payload]


def application(environ: dict, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/") or "/"

    if method == "GET" and path in ("/", "/index.html"):
        with open(WEB, encoding="utf-8") as fh:
            page = fh.read().replace(
                "<!--NOSCRIPT-->", export.static_summary(_STATE) if _STATE else ""
            )
        return _respond(start_response, "200 OK", page.encode(), "text/html; charset=utf-8")

    if method == "GET" and path == "/api/health":
        return _respond(
            start_response,
            "200 OK",
            json.dumps(
                {"ok": True, "dataset": DATASET, "cache": _cache_dir(), "out": _out_dir()}
            ).encode(),
            "application/json",
        )

    if method == "GET" and path == "/api/outputs":
        if not _STATE:
            _run()
        # the committed certificate and the three precomputed shocks ride along: this host
        # has no route that runs a shock, so the page must never need one
        payload = dict(_STATE, **export.hosted_extras(REPO_OUTPUTS))
        return _respond(
            start_response,
            "200 OK",
            json.dumps(payload, ensure_ascii=False).encode(),
            "application/json",
        )

    if method == "POST" and path == "/api/feed":
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        problem = inputs.check_body_size(length)
        if problem:
            return _respond(
                start_response,
                "413 Payload Too Large",
                json.dumps({"error": problem}).encode(),
                "application/json",
            )
        raw = environ["wsgi.input"].read(length).decode("utf-8", "replace") if length else "{}"
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            return _respond(
                start_response,
                "400 Bad Request",
                json.dumps({"error": f"invalid JSON: {exc}"}).encode(),
                "application/json",
            )
        item, problem = inputs.validate_item(payload)
        if problem:
            return _respond(
                start_response,
                "400 Bad Request",
                json.dumps({"error": problem}).encode(),
                "application/json",
            )
        room = inputs.check_feed_room(_feed_count(_feed_path()))
        if room:
            return _respond(
                start_response,
                "400 Bad Request",
                json.dumps({"error": room}).encode(),
                "application/json",
            )
        with open(_feed_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        out = _run()
        return _respond(
            start_response,
            "200 OK",
            json.dumps(
                {
                    "ok": True,
                    "diff": out.get("diff_vs_previous", {}),
                    "feed_items_used": out.get("feed_items_used", []),
                }
            ).encode(),
            "application/json",
        )

    return _respond(start_response, "404 Not Found", b"not found", "text/plain")


app = application  # gunicorn wsgi:app and Vercel both look for this
