"""The two background routes: start a re-run, then ask what became of it.

Validation stays synchronous, so a bad item is refused with 400 and never becomes a job.
Everything after that is `judge.add`, the same call the synchronous route makes, on a thread.
"""

from __future__ import annotations

import threading

from . import inputs, jobs, judge, runs

RUN_LOCK = threading.Lock()  # one desk run at a time: runs share the feed file and os.environ


def _run(payload, dataset, feed_path, out_dir, certificate, publish):
    with RUN_LOCK:
        return runs.run_item(payload, dataset, feed_path, out_dir, certificate, publish)


def start(payload, dataset: str, feed_path: str, out_dir: str, certificate, publish=None):
    """POST /api/rerun -> 202 with a job id, or 400 when the item itself is wrong."""
    _item, problem = inputs.validate_item(payload)
    if problem:
        return "400 Bad Request", {"error": problem}
    room = inputs.check_feed_room(len(judge.read_feed(feed_path)))
    if room:
        return "400 Bad Request", {"error": room}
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
        status, body = start(payload, deps["dataset"], deps["feed"](), deps["out"](),
                            deps["certificate"](), deps["publish"])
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
