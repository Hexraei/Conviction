"""The two background routes: start a re-run, then ask what became of it.

Validation stays synchronous, so a bad item is refused with 400 and never becomes a job.
Everything after that is `judge.add`, the same call the synchronous route makes, on a thread.
"""

from __future__ import annotations

import threading
import time

from . import inputs, jobs, judge, runs

RUN_LOCK = threading.Lock()  # one desk run at a time: runs share the feed file and os.environ


PRESS_GLOBAL = 3  # model-spending presses per window across everyone; a cached press is free
PRESS_PER_CLIENT = 10  # presses of any kind per client per window
WINDOW = 60.0
_HITS: dict[str, list[float]] = {}
_SPENT: list[float] = []
_GUARD = threading.Lock()


def _run(payload, dataset, feed_path, out_dir, certificate, publish):
    """A press writes its own stored run and never publishes: the page keeps the committed
    bundle, so one judge's press cannot change what everyone else sees."""
    jobs.report(0, len(runs.PHASES), "Waiting for another press to finish", list(runs.PHASES))
    with RUN_LOCK:
        return runs.run_item(payload, dataset, feed_path, out_dir, certificate, None)


def too_many(client: str, payload, dataset: str, out_dir: str) -> str | None:
    """None when the press may run, else why not. The cheap per-client check runs first, before
    any dataset work. A press the store can answer costs nothing against the global cap, so only
    a press that would call the model is counted there."""
    now = time.monotonic()
    with _GUARD:
        for key in [k for k, v in _HITS.items() if not v or now - v[-1] >= WINDOW]:
            del _HITS[key]  # expired clients only, so the table cannot grow without bound
        mine = [t for t in _HITS.get(client, []) if now - t < WINDOW]
        if len(mine) >= PRESS_PER_CLIENT:
            return "too many presses from this address, wait a minute"
        _HITS[client] = mine + [now]
    item = payload if isinstance(payload, dict) else {}
    cached = runs.find(out_dir, runs.cache_key(item, dataset))
    with _GUARD:
        _SPENT[:] = [t for t in _SPENT if now - t < WINDOW]
        if not cached and len(_SPENT) >= PRESS_GLOBAL:
            return "the desk is busy: 3 new presses a minute across all visitors, try again shortly"
        if not cached:
            _SPENT.append(now)
    return None


def start(payload, dataset: str, feed_path: str, out_dir: str, certificate, publish=None,
          client: str = "?"):
    """POST /api/rerun -> 202 with a job id, or 400 when the item itself is wrong."""
    _item, problem = inputs.validate_item(payload)
    if problem:
        return "400 Bad Request", {"error": problem}
    room = inputs.check_feed_room(len(judge.read_feed(feed_path)))
    if room:
        return "400 Bad Request", {"error": room}
    busy = too_many(client, payload, dataset, out_dir)
    if busy:
        return "429 Too Many Requests", {"error": busy}
    job = jobs.start(lambda: _run(payload, dataset, feed_path, out_dir, certificate, publish))
    return "202 Accepted", job


def status_of(job_id: str):
    """GET /api/rerun/<id> -> the state and clock, then the same body /api/feed returns."""
    job = jobs.status(job_id)
    if job is None:
        return "404 Not Found", {"error": "no such job"}
    return "200 OK", job


def route(method: str, path: str, environ: dict, start_response, deps: dict):
    """Everything /api/rerun needs, so wsgi.py keeps one line for both routes."""
    json_out, read_json = deps["json"], deps["read_json"]
    if method == "POST" and path == "/api/rerun":
        payload, error = read_json(environ, start_response)
        if error is not None:
            return error
        who = (environ.get("HTTP_X_FORWARDED_FOR") or environ.get("REMOTE_ADDR") or "?")
        status, body = start(payload, deps["dataset"], deps["feed"](), deps["out"](),
                             deps["certificate"](), None, who.split(",")[-1].strip())
        return json_out(start_response, status, body)
    if method == "GET" and path == "/api/rerun/runs":
        return json_out(start_response, "200 OK", {"runs": runs.listing(deps["out"]())})
    if method == "GET" and path.startswith("/api/rerun/runs/"):
        rec = runs.get(deps["out"](), path.rsplit("/", 1)[-1])
        if rec is None:
            return json_out(start_response, "404 Not Found", {"error": "no such stored run"})
        return json_out(start_response, "200 OK", rec)
    if method == "GET" and path.startswith("/api/rerun/"):
        status, body = status_of(path.rsplit("/", 1)[-1])
        return json_out(start_response, status, body)
    return json_out(start_response, "404 Not Found", {"error": "no such route"})
