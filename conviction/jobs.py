"""Background re-runs: a job id now, the answer when the desk is done.

The synchronous route holds the process for the whole run. On the stub bundle that is a
couple of seconds and a judge can wait; on a bundle of a few thousand documents the proxy
gives up long before the desk finishes and the judge sees a cut connection. A job runs the
same engine call on a thread, answers with an id at once, and lets the page ask again.

`status` never takes the run lock: it reads the job record, so polling is answered while the
desk is working. Nothing here decides what a run means: `work` is the same function the
synchronous route calls, so a job cannot answer with something that route would not.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

MAX_JOBS = 20  # a judge adds a handful; this only stops an unbounded dict on a long-lived box
KEEP_SECONDS = 3600  # an answer stays readable for an hour, then the id is gone
TERMINAL = ("done", "failed")

JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()
_HERE = threading.local()  # the job the current thread is working for, so deep code can report


def report(step: int, of: int, label: str, left: list[str] | None = None) -> None:
    """Say which part of the run is in progress. A no-op outside a job, so the engine can call
    it from anywhere without knowing whether a page is watching."""
    job = getattr(_HERE, "job", None)
    if job is None:
        return
    with _LOCK:
        job["progress"] = {"step": step, "of": of, "label": label, "left": left or [],
                           "since_s": round(time.time() - job["started_monotonic"], 1)}


def _forget() -> None:
    """Drop finished jobs past KEEP_SECONDS, then the oldest finished ones over MAX_JOBS."""
    now = time.time()
    for job_id, job in list(JOBS.items()):
        if job["finished_at"] and now - job["finished_at"] > KEEP_SECONDS:
            JOBS.pop(job_id, None)
    while len(JOBS) > MAX_JOBS:
        finished = [(j["finished_at"] or now, i) for i, j in JOBS.items()
                    if j["status"] in TERMINAL]
        if not finished:
            break
        JOBS.pop(min(finished)[1], None)


def start(work: Callable[[], tuple[str, dict]]) -> dict:
    """Run `work` on a thread. It returns (status, body); the job keeps the answer."""
    job: dict = {
        "job_id": "job-" + uuid.uuid4().hex[:16],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "queued",
        "started_monotonic": time.time(),
        "finished_at": None,
        "result": None,
        "code": None,
        "error": None,
        "progress": None,
    }
    with _LOCK:
        _forget()
        JOBS[job["job_id"]] = job

    def run() -> None:
        _HERE.job = job
        with _LOCK:
            job["status"] = "running"
        try:
            code, body = work()
            with _LOCK:
                job.update(status="done", code=code, result=body, finished_at=time.time())
        except Exception as exc:  # a failed run is reported, never a dead poll
            with _LOCK:
                job.update(status="failed", finished_at=time.time(),
                           error=f"{type(exc).__name__}: {exc}")

    threading.Thread(target=run, name=f"rerun-{job['job_id']}", daemon=True).start()
    return {"job_id": job["job_id"], "started_at": job["started_at"]}


def status(job_id: str) -> dict | None:
    """What the page polls: the state, the clock, and the answer once there is one."""
    with _LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        end = job["finished_at"] or time.time()
        out: dict = {
            "job_id": job["job_id"],
            "status": job["status"],
            "elapsed_s": round(end - job["started_monotonic"], 1),
        }
        if job["progress"] and job["status"] not in TERMINAL:
            out["progress"] = dict(job["progress"], now_s=out["elapsed_s"])
        if job["status"] == "done":
            out["result"] = job["result"]
        elif job["status"] == "failed":
            out["error"] = job["error"]
        return out
