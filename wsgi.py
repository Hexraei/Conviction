"""The Conviction app as a WSGI callable: one app, every host.

    gunicorn wsgi:app        # any container or VM host
    vercel deploy            # api/index.py re-exports this app; see vercel.json

Hosts with a read-only filesystem (Vercel, most serverless platforms) get their
writes redirected to a temp directory chosen at runtime. The committed outputs
and the committed data cache stay the read-only baseline, so a cold start can
answer without touching the network.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
from urllib.parse import urlsplit

from conviction import drills, export, inputs, judge, pipeline, report, serving
from conviction.live import DIR_ENV
from conviction.shock import ShockError

HERE = os.path.dirname(os.path.abspath(__file__))
# Default to the committed stub, resolved from this file so the working directory
# cannot change which dataset the app serves. A cold Vercel start must not try a
# live pull: there is no cache there and the first request would hang.
DATASET = os.environ.get("CONVICTION_DATASET") or os.path.join(HERE, "data", "stub")
DATASET = DATASET if DATASET in ("live", "live-nse") else os.path.abspath(DATASET)
WEB = os.path.join(HERE, "conviction", "web", "index.html")
APP_JS = os.path.join(HERE, "conviction", "web", "app.js")
MANIP_JS = os.path.join(HERE, "conviction", "web", "manipulation.js")
REPO_OUTPUTS = os.path.join(HERE, "outputs")
REPO_CACHE = os.path.join(HERE, "data", "cache", "live")
# A committed live pull, when the repository carries one: the bundle the desk read, and the
# outputs of that run. Dropping both into the repo is what switches the page over; with
# either missing the page serves the stub, so a half-copied bundle cannot break it.
LIVE_BUNDLE = os.path.join(HERE, "data", "live")
LIVE_OUTPUTS = os.path.join(HERE, "outputs", "live")
MAX_BODY_BYTES = inputs.MAX_BODY_BYTES  # Vercel's request body cap, enforced in one place


def _read_asset(path: str) -> bytes:
    """Read a shipped file once, at import: it cannot change while the process runs."""
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def _committed_live() -> str:
    """The committed live bundle the repository carries, or "" when it carries none."""
    return serving.committed_live(LIVE_BUNDLE, LIVE_OUTPUTS)


_LIVE = "" if os.environ.get("CONVICTION_DATASET") else _committed_live()
if _LIVE:  # a committed live pull wins over the stub, and says so on the page
    DATASET = _LIVE
    REPO_OUTPUTS = LIVE_OUTPUTS
PAGE_HTML = _read_asset(WEB)  # one read per process, not one per request
APP_JS_BYTES = _read_asset(APP_JS)
MANIP_JS_BYTES = _read_asset(MANIP_JS)
MANIP_JSON = os.path.join(REPO_OUTPUTS, "manipulation.json")  # written by the engine run; absent until then
EXTRAS = export.hosted_extras(REPO_OUTPUTS)  # the committed certificate and shocks, read once

_STATE: dict = {}
_PATHS: dict[str, str] = {}
_SHOCKS: dict = {}
_DRILLS: dict = {}
_CFG: dict = {"as_of": None}
_LOCK = threading.Lock()  # one run at a time: runs share the feed file, _STATE and os.environ
MAX_SHOCK_CACHE = 32
COMPANY_CODE = re.compile(r"[A-Z0-9]{1,12}")
JSON = "application/json"
FEED_LIMIT = 10  # feed posts per client per window: each one re-runs the whole desk
FEED_WINDOW_SECONDS = 60
FEED_GLOBAL_LIMIT = 60  # feed posts per window across all clients
_HITS: dict[str, list[float]] = {}

# Every response carries these. They are cheap, they close the obvious holes
# (sniffing, framing, referrer leakage) and a reviewer can check them with curl.
SECURITY_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "geolocation=(), microphone=(), camera=()"),
]


# The page carries no inline script: its one script is app.js, served from this origin,
# so the policy names this origin and nothing else. Inline style attributes are allowed
# because the page sets bar widths through style, which cannot execute code.
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
# Cached bodies are revalidated every time: a feed post re-runs the desk, so the data
# behind these responses can change between two requests.
CACHE_CONTROL = "public, max-age=0, must-revalidate"
GZIP_MIN_BYTES = 1024  # below this, the gzip envelope costs more than it saves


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
    if "out" not in _PATHS:
        _PATHS["out"] = os.environ.get("CONVICTION_OUT") or _writable(
            REPO_OUTPUTS, "conviction-out-"
        )
    return _PATHS["out"]


def _feed_path() -> str:
    if "feed" not in _PATHS:
        _PATHS["feed"] = os.environ.get("CONVICTION_FEED") or os.path.join(
            _writable(os.path.join(HERE, "data"), "conviction-feed-"), "feed_extra.jsonl"
        )
    return _PATHS["feed"]


def _cache_dir() -> str | None:
    """On a read-only host, copy the committed cache to /tmp so live runs still work."""
    if "cache" not in _PATHS:
        if os.path.isdir(REPO_CACHE):
            probe = os.path.join(REPO_CACHE, ".write-test")
            try:
                with open(probe, "w", encoding="utf-8") as fh:
                    fh.write("ok")
                os.remove(probe)
                _PATHS["cache"] = REPO_CACHE
            except OSError:
                target = os.path.join(tempfile.mkdtemp(prefix="conviction-cache-"), "live")
                shutil.copytree(REPO_CACHE, target)
                _PATHS["cache"] = target
        else:
            _PATHS["cache"] = os.path.join(tempfile.mkdtemp(prefix="conviction-cache-"), "live")
    return _PATHS["cache"]


def set_state(outputs: dict) -> None:
    """Publish a finished run to the app. The local server runs the desk once before it serves."""
    with _LOCK:
        _STATE.clear()
        _STATE.update(outputs)


def configure(dataset: str, out: str, feed: str, as_of: str | None = None) -> None:
    """Point the app at a dataset and output paths (the local server does this at start-up)."""
    global DATASET
    DATASET = dataset
    _PATHS["out"], _PATHS["feed"] = out, feed
    _CFG["as_of"] = as_of
    _STATE.clear()
    _SHOCKS.clear()


def _judge_out() -> str:
    """Where a judge-triggered run writes: never the repository.

    A judge adding an item must not be able to edit the committed bundle, on a host whose
    filesystem is writable. The page reads runs from memory, so the temporary directory is
    enough; the committed outputs stay exactly as they were checked in.
    """
    if "judge_out" not in _PATHS:
        _PATHS["judge_out"] = tempfile.mkdtemp(prefix="conviction-judge-")
    return _PATHS["judge_out"]


def _run(
    model_focus: list[str] | None = None,
    out_dir: str | None = None,
    feed_path: str | None = None,
    publish: bool = True,
) -> dict:
    """One full pass of the desk. The caller holds _LOCK."""
    if DATASET in ("live", "live-nse"):
        _pin_live_cache()
    out_dir = out_dir or _out_dir()
    out = pipeline.run(
        DATASET,
        out_dir,
        feed_path=feed_path or _feed_path(),
        as_of=_CFG["as_of"],
        model_focus=model_focus,
    )
    try:
        report.write(out, out_dir)
    except OSError:
        pass
    if publish:
        _STATE.clear()
        _STATE.update(out)
    return out


def _pin_live_cache() -> None:
    """Point a live run at the newest recorded bundle, so a request never pulls.

    A bundle is named for the day it was pulled, so after midnight IST the adapter would
    look in a new, empty directory and start a full pull inside the request that asked
    for a re-run. Pinning the newest bundle with a meta.json keeps the desk answering
    from the data it was pulled with; the run says which fetch time it read.
    """
    if os.environ.get(DIR_ENV):
        return
    root = _cache_dir()
    if not root or not os.path.isdir(root):
        return
    bundles = sorted(
        d for d in os.listdir(root) if os.path.exists(os.path.join(root, d, "meta.json"))
    )
    if bundles:
        os.environ[DIR_ENV] = os.path.join(root, bundles[-1])


def _run_meta() -> dict:
    """outputs/run_meta.json as written by the last run, or {} when there is none."""
    return serving.run_meta(REPO_OUTPUTS)


def _committed() -> dict | None:
    """The committed run, rebuilt from outputs/. None when it does not describe this dataset."""
    meta = _run_meta()
    if not meta or not _committed_dataset(meta):
        return None
    summary = meta
    # The plain-English copy is committed as Markdown alongside the JSON outputs.
    # Keep it byte-for-text intact; it includes per-name explanations and disclosures.
    explain_path = os.path.join(REPO_OUTPUTS, "explain.md")
    if os.path.isfile(explain_path):
        with open(explain_path, encoding="utf-8") as fh:
            summary["explain_md"] = fh.read()
    # run_meta.json keeps a trimmed forecast list (company and probability only). The per-file
    # JSON holds the full records, so drop those keys here and let collect() fill them in.
    trimmed = ("forecasts", "calibration", "portfolio", "screening", "citations")
    return export.collect(REPO_OUTPUTS, {k: v for k, v in summary.items() if k not in trimmed})


def _state() -> dict:
    """The data the page shows. A cold start serves the committed run instead of computing one:
    a serverless request is killed long before a model-argued run could finish."""
    if _STATE:  # the common path takes no lock, so reads never queue behind a long run
        return dict(_STATE)
    with _LOCK:
        if not _STATE:
            _STATE.update(_committed() or _run())
        return dict(_STATE)


def _respond(start_response, status: str, payload: bytes, ctype: str):
    headers = [("Content-Type", ctype), ("Content-Length", str(len(payload)))]
    headers += SECURITY_HEADERS + [("Content-Security-Policy", CSP)]
    start_response(status, headers)
    return [payload]


def _etag(payload: bytes) -> str:
    """A weak tag over the identity bytes: one entity, gzipped or not."""
    return 'W/"' + hashlib.sha256(payload).hexdigest()[:32] + '"'


def _gzip_ok(environ: dict) -> bool:
    """True when the client asks for gzip and has not refused it with q=0."""
    for part in (environ.get("HTTP_ACCEPT_ENCODING") or "").split(","):
        name, _, params = part.strip().partition(";")
        if name.strip().lower() not in ("gzip", "*"):
            continue
        q = re.search(r"q=([0-9.]+)", params)
        return not q or float(q.group(1)) > 0
    return False


def _cached(start_response, environ: dict, payload: bytes, ctype: str):
    """A body a client may hold: a 304 when it already has this one, gzip when it allows.

    The tag is over the uncompressed bytes, so a repeat costs one hash and no transfer.
    """
    tag = _etag(payload)
    headers = [
        ("Content-Type", ctype),
        ("ETag", tag),
        ("Cache-Control", CACHE_CONTROL),
        ("Vary", "Accept-Encoding"),
    ]
    seen = [
        t.strip().removeprefix("W/")
        for t in (environ.get("HTTP_IF_NONE_MATCH") or "").split(",")
    ]
    if tag.removeprefix("W/") in seen:
        start_response("304 Not Modified", headers + SECURITY_HEADERS)
        return [b""]
    body = payload
    if len(payload) >= GZIP_MIN_BYTES and _gzip_ok(environ):
        body = gzip.compress(payload, 6, mtime=0)  # fixed mtime keeps the bytes stable
        headers.append(("Content-Encoding", "gzip"))
    headers.append(("Content-Length", str(len(body))))
    start_response("200 OK", headers + SECURITY_HEADERS + [("Content-Security-Policy", CSP)])
    return [body]


def _json(start_response, status: str, payload: dict):
    return _respond(start_response, status, json.dumps(payload, ensure_ascii=False).encode(), JSON)


def _read_json(environ: dict, start_response):
    """The request body as a JSON value, or (None, a ready error response)."""
    host = environ.get("HTTP_HOST", "")
    origin = environ.get("HTTP_ORIGIN")
    if origin and urlsplit(origin).netloc != host:
        return None, _json(start_response, "403 Forbidden", {"error": "cross-origin request"})
    if JSON not in (environ.get("CONTENT_TYPE") or ""):
        return None, _json(
            start_response, "415 Unsupported Media Type", {"error": "send application/json"}
        )
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return None, _json(
            start_response, "400 Bad Request", {"error": "Content-Length must be a number"}
        )
    problem = inputs.check_body_size(length)
    if problem:
        return None, _json(start_response, "413 Payload Too Large", {"error": problem})
    raw = environ["wsgi.input"].read(length).decode("utf-8", "replace") if length else "{}"
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as exc:
        return None, _json(start_response, "400 Bad Request", {"error": f"invalid JSON: {exc}"})


def _shock(payload: object, start_response):
    """POST /api/shock {preset, company}. One run at a time; each answer is kept, because
    the desk is deterministic and a repeat is free."""
    body = payload if isinstance(payload, dict) else {}
    preset, company = str(body.get("preset") or ""), str(body.get("company") or "").upper()
    if company and not COMPANY_CODE.fullmatch(company):
        return _json(
            start_response, "400 Bad Request", {"error": "company must be a short code such as A21"}
        )
    known = {f["company"] for f in _state().get("forecasts", [])}
    if company and known and company not in known:
        return _json(start_response, "400 Bad Request", {"error": "unknown company"})
    key = (DATASET, preset, company)
    with _LOCK:  # shock runs clear model keys from os.environ for their duration
        if key not in _SHOCKS:
            try:
                result = export.run_shock(
                    DATASET, preset, company, certificate=EXTRAS.get("certificate")
                )
            except ShockError as exc:
                return _json(start_response, "400 Bad Request", {"error": str(exc)})
            if len(_SHOCKS) >= MAX_SHOCK_CACHE:
                _SHOCKS.pop(next(iter(_SHOCKS)))
            _SHOCKS[key] = result
        return _json(start_response, "200 OK", _SHOCKS[key])


def _over_limit(environ: dict) -> bool:
    """True when this client, or the app as a whole, has hit the feed-post cap in the window.

    The per-client key is the last X-Forwarded-For entry (the one the host's proxy added)
    or REMOTE_ADDR; a client-supplied header cannot lower the global cap, which bounds the
    number of whole-desk re-runs whatever identity a caller claims.
    """
    forwarded = environ.get("HTTP_X_FORWARDED_FOR") or environ.get("REMOTE_ADDR") or "?"
    client = forwarded.split(",")[-1].strip()
    now = time.monotonic()
    with _LOCK:
        for key in [k for k, v in _HITS.items() if not v or now - v[-1] >= FEED_WINDOW_SECONDS]:
            del _HITS[key]  # expired clients only: an active one is never evicted
        recent = [t for t in _HITS.get(client, []) if now - t < FEED_WINDOW_SECONDS]
        total = sum(len(v) for v in _HITS.values())
        if len(recent) >= FEED_LIMIT or total >= FEED_GLOBAL_LIMIT:
            return True
        _HITS[client] = recent + [now]
    return False


def _publish(out: dict) -> None:
    _STATE.clear()
    _STATE.update(out)


def _feed(payload: object, start_response):
    """POST /api/feed: validate, append, and answer with what the item did to the desk."""
    with _LOCK:
        status, body = judge.add(
            DATASET, payload, _feed_path(), _judge_out(), EXTRAS.get("certificate"), _publish
        )
    return _json(start_response, status, body)


def _replay(payload: object, start_response):
    """POST /api/feed/replay: the same answer again from the items, on any instance."""
    with _LOCK:
        status, body = judge.replay(
            DATASET, payload, _feed_path(), _judge_out(), EXTRAS.get("certificate"), _publish
        )
    return _json(start_response, status, body)


def _drill_table() -> dict:
    """The red-team case list, screened against the bundle this app serves, once per process."""
    if not _DRILLS:
        try:
            _DRILLS.update(drills.build(DATASET, REPO_OUTPUTS))
        except Exception:  # a case list that cannot run must not take the page with it
            return {"unavailable": "the case list could not be run on this deployment"}
    return _DRILLS


def _served_name() -> str:
    """The manifest name of the bundle this app serves, or "" when it cannot be read."""
    return serving.served_name(DATASET)


def _committed_dataset(meta: dict | None = None) -> bool:
    """True when the committed outputs describe the bundle this app serves."""
    return serving.committed_dataset(DATASET, REPO_OUTPUTS, meta)


def _health() -> dict:
    """Labels and booleans only: no server path leaves this process."""
    live = _served_name() == "live-nse"
    committed = _committed_dataset()
    return {
        "ok": True,
        "dataset": "live" if live else "committed stub" if committed else "custom",
        "committed_run_available": committed,
        # what the repo carries, which is what decided the label above
        "committed_live_bundle": bool(_committed_live()),
    }


def _dispatch(environ: dict, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/") or "/"
    if method == "GET" and path in ("/", "/index.html"):
        if not PAGE_HTML:
            return _respond(
                start_response, "500 Internal Server Error", b"page missing", "text/plain"
            )
        summary = export.static_summary(_state()).encode()
        page = PAGE_HTML.replace(b"<!--NOSCRIPT-->", summary)
        return _cached(start_response, environ, page, "text/html; charset=utf-8")
    if method == "GET" and path == "/app.js":
        if not APP_JS_BYTES:
            return _respond(start_response, "404 Not Found", b"not found", "text/plain")
        return _cached(start_response, environ, APP_JS_BYTES, "text/javascript; charset=utf-8")
    if method == "GET" and path == "/manipulation.js":
        if not MANIP_JS_BYTES:
            return _respond(start_response, "404 Not Found", b"not found", "text/plain")
        return _cached(start_response, environ, MANIP_JS_BYTES, "text/javascript; charset=utf-8")
    if method == "GET" and path == "/api/manipulation":
        body = _read_asset(MANIP_JSON)  # a small file, read per request so a fresh run shows without a restart
        if not body:
            return _json(start_response, "404 Not Found", {"error": "no manipulation results published"})
    if method == "GET" and path == "/api/drills":
        body = json.dumps(_drill_table(), ensure_ascii=False).encode()
        return _cached(start_response, environ, body, JSON)
    if method == "GET" and path == "/api/health":
        return _json(start_response, "200 OK", _health())
    if method == "GET" and path == "/api/outputs":
        # the committed certificate and the three precomputed shocks ride along, so the page
        # never needs a route that runs a shock just to be complete
        body = json.dumps(dict(_state(), **EXTRAS), ensure_ascii=False).encode()
        return _cached(start_response, environ, body, JSON)
    if method == "POST" and path in ("/api/feed", "/api/feed/replay", "/api/shock"):
        if path.startswith("/api/feed") and _over_limit(environ):
            return _json(start_response, "429 Too Many Requests", {"error": "slow down"})
        payload, error = _read_json(environ, start_response)
        if error is not None:
            return error
        handler = {
            "/api/feed": _feed,
            "/api/feed/replay": _replay,
            "/api/shock": _shock,
        }[path]
        return handler(payload, start_response)
    return _respond(start_response, "404 Not Found", b"not found", "text/plain")


def application(environ: dict, start_response):
    try:
        return _dispatch(environ, start_response)
    except Exception:  # never leak a traceback or a path to the caller
        return _json(start_response, "500 Internal Server Error", {"error": "internal error"})


app = application  # gunicorn wsgi:app and Vercel both look for this
